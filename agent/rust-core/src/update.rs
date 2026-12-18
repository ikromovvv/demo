//! Offline verification for Windows update metadata and packages.
//!
//! The release publisher signs the exact UTF-8 JSON manifest bytes with Ed25519.
//! The signature is a detached, raw 64-byte value. Consumers must provision the
//! trusted key and installed version independently of the candidate package.

use std::cmp::Ordering;
use std::fs;
use std::io::{self, Read, Write};
use std::path::{Component, Path};

use anyhow::{Context, Result, ensure};
use ring::signature::{ED25519, UnparsedPublicKey};
use semver::Version;
use serde::Deserialize;
use sha2::{Digest, Sha256};

pub const MAX_MANIFEST_BYTES: u64 = 8 * 1024;
pub const MAX_ARTIFACT_BYTES: u64 = 512 * 1024 * 1024;

#[derive(Clone, Copy, Debug, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "kebab-case")]
pub enum Product {
    Desktop,
    RenderAgent,
}

#[derive(Clone, Copy, Debug, Deserialize, PartialEq, Eq)]
pub enum Target {
    #[serde(rename = "windows-x86_64")]
    WindowsX86_64,
    #[serde(rename = "windows-aarch64")]
    WindowsAarch64,
}

#[derive(Clone, Copy, Debug, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "kebab-case")]
pub enum Channel {
    Stable,
    Beta,
    Nightly,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Manifest {
    schema: u32,
    product: Product,
    target: Target,
    channel: Channel,
    version: String,
    expires_at: u64,
    size_bytes: u64,
    sha256: String,
}

pub struct UpdatePolicy<'a> {
    pub trusted_key: Option<&'a [u8; 32]>,
    pub product: Product,
    pub target: Target,
    pub channel: Channel,
    pub installed_version: &'a Version,
    /// Current trusted wall-clock time in seconds since the Unix epoch.
    pub now: u64,
}

/// Authenticated release metadata. Construct it by verifying a signed manifest.
#[derive(Debug)]
pub struct VerifiedRelease {
    version: Version,
    size_bytes: u64,
    sha256: [u8; 32],
}

/// Verify the signature before interpreting fields from the candidate manifest.
/// Both size and signature are checked before decoding the signed JSON.
pub fn verify_manifest(
    policy: &UpdatePolicy<'_>,
    manifest: impl Read,
    signature: &[u8],
) -> Result<VerifiedRelease> {
    let key = policy
        .trusted_key
        .context("Update signing key is not configured")?;
    ensure!(signature.len() == 64, "Invalid manifest signature length");

    let mut bytes = Vec::new();
    manifest
        .take(MAX_MANIFEST_BYTES + 1)
        .read_to_end(&mut bytes)
        .context("Could not read update manifest")?;
    ensure!(
        bytes.len() as u64 <= MAX_MANIFEST_BYTES,
        "Update manifest is too large"
    );
    UnparsedPublicKey::new(&ED25519, key)
        .verify(&bytes, signature)
        .map_err(|_| anyhow::anyhow!("Invalid update manifest signature"))?;

    // Serde also accepts positional structs and externally tagged unit variants.
    // Keep the typed parse on the original bytes to catch duplicate keys.
    let shape: serde_json::Value =
        serde_json::from_slice(&bytes).context("Invalid update manifest")?;
    ensure!(
        shape.is_object()
            && ["product", "target", "channel"]
                .iter()
                .all(|field| shape[*field].is_string()),
        "Invalid update manifest shape"
    );
    let manifest: Manifest = serde_json::from_slice(&bytes).context("Invalid update manifest")?;
    ensure!(manifest.schema == 1, "Unsupported update manifest schema");
    ensure!(
        manifest.product == policy.product,
        "Update product does not match"
    );
    ensure!(
        manifest.target == policy.target,
        "Update target does not match"
    );
    ensure!(
        manifest.channel == policy.channel,
        "Update channel does not match"
    );
    ensure!(
        manifest.expires_at > policy.now,
        "Update manifest has expired"
    );

    let version = Version::parse(&manifest.version).context("Invalid release version")?;
    if policy.channel == Channel::Stable {
        ensure!(
            version.pre.is_empty(),
            "Stable updates require a final release"
        );
    }
    ensure!(
        version.cmp_precedence(policy.installed_version) == Ordering::Greater,
        "Update version must be newer than the installed version"
    );
    ensure!(
        (1..=MAX_ARTIFACT_BYTES).contains(&manifest.size_bytes),
        "Invalid update artifact size"
    );
    let mut sha256 = [0; 32];
    hex::decode_to_slice(manifest.sha256, &mut sha256).context("Invalid update SHA-256")?;
    Ok(VerifiedRelease {
        version,
        size_bytes: manifest.size_bytes,
        sha256,
    })
}

impl VerifiedRelease {
    pub fn version(&self) -> &Version {
        &self.version
    }

    pub fn size_bytes(&self) -> u64 {
        self.size_bytes
    }

    /// Verify a package stream with bounded memory. Use the same verified bytes
    /// for subsequent processing to avoid replacing the package after this check.
    pub fn verify_artifact(&self, artifact: impl Read) -> Result<()> {
        self.verify_and_copy(artifact, io::sink())
    }

    /// Copy into a temporary file in a trusted, private directory and publish
    /// only after matching the signed length and digest. Never replace a file.
    pub fn stage_artifact(&self, artifact: impl Read, destination: &Path) -> Result<()> {
        // Validate before Windows path normalization can hide parent components.
        ensure!(destination.file_name().is_some(), "Missing file name");
        for part in destination.components() {
            ensure!(
                part != Component::ParentDir,
                "Staging path contains a parent component"
            );
            if let Component::Normal(name) = part {
                ensure!(
                    !name.as_encoded_bytes().contains(&b':'),
                    "Unexpected stream name"
                );
            }
        }
        let destination = std::path::absolute(destination)?;
        let directory = destination.parent().context("Missing staging directory")?;
        for ancestor in directory.ancestors() {
            let metadata = fs::symlink_metadata(ancestor)?;
            ensure!(
                metadata.is_dir() && !is_link_or_reparse(&metadata),
                "Expected a staging directory without links"
            );
        }
        #[cfg(unix)]
        {
            use std::os::unix::fs::MetadataExt;
            let info = fs::symlink_metadata(directory)?;
            ensure!(
                info.mode() & 0o077 == 0 && info.uid() == unsafe { libc::geteuid() },
                "Expected an owner-only staging directory"
            );
        }
        let mut staged = tempfile::Builder::new()
            .prefix(".demolens-stage-")
            .tempfile_in(directory)?;
        self.verify_and_copy(artifact, &mut staged)?;
        staged.flush()?;
        staged.as_file().sync_all()?;
        staged.persist_noclobber(destination)?;
        Ok(())
    }

    fn verify_and_copy(&self, mut artifact: impl Read, mut output: impl Write) -> Result<()> {
        let mut remaining = self.size_bytes;
        let mut hash = Sha256::new();
        let mut buffer = [0; 32 * 1024];
        while remaining > 0 {
            let chunk_len = remaining.min(buffer.len() as u64) as usize;
            artifact
                .read_exact(&mut buffer[..chunk_len])
                .context("Could not read the declared update artifact size")?;
            hash.update(&buffer[..chunk_len]);
            output.write_all(&buffer[..chunk_len])?;
            remaining -= chunk_len as u64;
        }
        loop {
            match artifact.read(&mut buffer[..1]) {
                Ok(0) => break,
                Ok(_) => anyhow::bail!("Update artifact exceeds the declared size"),
                Err(error) if error.kind() == io::ErrorKind::Interrupted => continue,
                Err(error) => return Err(error).context("Could not determine update artifact end"),
            }
        }
        let computed: [u8; 32] = hash.finalize().into();
        ensure!(
            computed == self.sha256,
            "Update artifact SHA-256 does not match"
        );
        Ok(())
    }
}

/// Reject Unix symlinks and Windows filesystem reparse points such as junctions.
pub fn is_link_or_reparse(metadata: &fs::Metadata) -> bool {
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        const FILE_ATTRIBUTE_REPARSE_POINT: u32 = 0x400;
        if metadata.file_attributes() & FILE_ATTRIBUTE_REPARSE_POINT != 0 {
            return true;
        }
    }
    metadata.file_type().is_symlink()
}

#[cfg(test)]
mod tests {
    use super::*;
    use ring::rand::SystemRandom;
    use ring::signature::{Ed25519KeyPair, KeyPair};
    use serde_json::{Value, json};

    fn keypair() -> Ed25519KeyPair {
        let key = Ed25519KeyPair::generate_pkcs8(&SystemRandom::new()).unwrap();
        Ed25519KeyPair::from_pkcs8(key.as_ref()).unwrap()
    }

    fn policy<'a>(key: &'a Ed25519KeyPair, version: &'a Version) -> UpdatePolicy<'a> {
        UpdatePolicy {
            trusted_key: Some(key.public_key().as_ref().try_into().unwrap()),
            product: Product::Desktop,
            target: Target::WindowsX86_64,
            channel: Channel::Stable,
            installed_version: version,
            now: 100,
        }
    }

    fn manifest(artifact: &[u8]) -> Value {
        json!({
            "schema": 1, "product": "desktop", "target": "windows-x86_64", "channel": "stable",
            "version": "1.2.0", "expires_at": 101, "size_bytes": artifact.len(),
            "sha256": hex::encode(Sha256::digest(artifact)),
        })
    }

    fn signed(
        key: &Ed25519KeyPair,
        policy: &UpdatePolicy<'_>,
        metadata: &Value,
    ) -> Result<VerifiedRelease> {
        let bytes = serde_json::to_vec(metadata).unwrap();
        verify_manifest(policy, bytes.as_slice(), key.sign(&bytes).as_ref())
    }

    #[test]
    fn staging_discards_partial_bytes_on_read_failure() {
        struct Broken;
        impl Read for Broken {
            fn read(&mut self, _: &mut [u8]) -> io::Result<usize> {
                Err(io::Error::other("source disconnected"))
            }
        }

        let root = tempfile::tempdir().unwrap();
        let dir = root.path().canonicalize().unwrap();
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            fs::set_permissions(&dir, fs::Permissions::from_mode(0o700)).unwrap();
        }
        let key = keypair();
        let installed = Version::new(1, 0, 0);
        let bytes = vec![42; 100_001];
        let release = signed(&key, &policy(&key, &installed), &manifest(&bytes)).unwrap();
        let source = bytes[..65536].chain(Broken);
        let error = release
            .stage_artifact(source, &dir.join("package.zip"))
            .unwrap_err();
        assert_eq!(error.root_cause().to_string(), "source disconnected");
        assert_eq!(fs::read_dir(dir).unwrap().count(), 0);
    }

    #[test]
    fn rejects_signed_positional_struct_and_tagged_variants() {
        let key = keypair();
        let installed = Version::new(1, 0, 0);
        let policy = policy(&key, &installed);
        let mut data = manifest(b"x");
        let array = json!([
            1,
            "desktop",
            "windows-x86_64",
            "stable",
            "1.2.0",
            101,
            1,
            data["sha256"]
        ]);
        assert!(signed(&key, &policy, &array).is_err());
        for field in ["product", "target", "channel"] {
            let value = data[field].take();
            data[field] = json!({(value.as_str().unwrap()): null});
            assert!(signed(&key, &policy, &data).is_err());
            data[field] = value;
        }
    }

    #[test]
    fn authenticates_exact_streamed_artifact_and_rejects_changes() {
        let key = keypair();
        let installed = Version::new(1, 0, 0);
        let policy = policy(&key, &installed);
        let artifact = vec![0xBE; 100_001];
        let release = signed(&key, &policy, &manifest(&artifact)).unwrap();
        assert_eq!(release.version(), &Version::new(1, 2, 0));
        assert_eq!(release.size_bytes(), artifact.len() as u64);
        release.verify_artifact(artifact.as_slice()).unwrap();
        assert!(
            release
                .verify_artifact(&artifact[..artifact.len() - 1])
                .is_err()
        );
        let mut changed = artifact;
        changed[65_536] ^= 1;
        assert!(release.verify_artifact(changed.as_slice()).is_err());
        changed[65_536] ^= 1;
        changed.push(0);
        assert!(release.verify_artifact(changed.as_slice()).is_err());
    }

    #[test]
    fn rejects_missing_trust_wrong_key_unsigned_tampered_or_oversized_data() {
        let key = keypair();
        let outsider = keypair();
        let installed = Version::new(1, 0, 0);
        let mut policy = policy(&key, &installed);
        let mut bytes = serde_json::to_vec(&manifest(b"package")).unwrap();
        let valid_signature = key.sign(&bytes);
        assert!(
            verify_manifest(&policy, bytes.as_slice(), outsider.sign(&bytes).as_ref()).is_err()
        );
        assert!(verify_manifest(&policy, bytes.as_slice(), &[]).is_err());
        bytes.push(b' ');
        assert!(verify_manifest(&policy, bytes.as_slice(), valid_signature.as_ref()).is_err());
        assert!(verify_manifest(&policy, io::repeat(b' '), valid_signature.as_ref()).is_err());
        policy.trusted_key = None;
        let unreadable = io::empty();
        assert!(
            verify_manifest(&policy, unreadable, valid_signature.as_ref())
                .unwrap_err()
                .to_string()
                .contains("key is not configured")
        );
    }

    #[test]
    fn rejects_signed_metadata_outside_the_policy() {
        let key = keypair();
        let installed = Version::new(1, 0, 0);
        let policy = policy(&key, &installed);
        for (field, bad_value) in [
            ("schema", json!(2)),
            ("product", json!("render-agent")),
            ("target", json!("windows-aarch64")),
            ("channel", json!("beta")),
            ("expires_at", json!(100)),
            ("version", json!("0.9.0")),
            ("version", json!("1.0.0")),
            ("version", json!("1.0.0+repack")),
            ("version", json!("1.2.0-beta.1")),
            ("version", json!("v1.2.0")),
            ("size_bytes", json!(0)),
            ("size_bytes", json!(MAX_ARTIFACT_BYTES + 1)),
            ("sha256", json!("ab")),
            ("unrecognized", json!(true)),
        ] {
            let mut metadata = manifest(b"package");
            metadata[field] = bad_value;
            assert!(
                signed(&key, &policy, &metadata).is_err(),
                "invalid {field} was accepted"
            );
        }
    }

    #[test]
    fn beta_can_upgrade_a_prerelease_for_the_same_product_and_target() {
        let key = keypair();
        let installed = Version::parse("1.2.0-beta.2").unwrap();
        let mut policy = policy(&key, &installed);
        policy.product = Product::RenderAgent;
        policy.target = Target::WindowsAarch64;
        policy.channel = Channel::Beta;
        let mut metadata = manifest(b"package");
        metadata["product"] = json!("render-agent");
        metadata["target"] = json!("windows-aarch64");
        metadata["channel"] = json!("beta");
        metadata["version"] = json!("1.2.0-beta.10");
        assert!(signed(&key, &policy, &metadata).is_ok());
    }
}
