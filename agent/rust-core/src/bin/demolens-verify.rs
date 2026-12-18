//! Offline verification and staging.
use std::env;
use std::ffi::OsStr;
use std::fs::{self, File};
use std::io::Read;
use std::path::Path;
use std::process::ExitCode;
use std::time::{SystemTime, UNIX_EPOCH};

use anyhow::{Context, Result, bail, ensure};
use demolens_core::update::{
    Channel, Product, Target, UpdatePolicy, has_reserved_stage_component, is_link_or_reparse,
    verify_manifest,
};
use semver::Version;
use serde_json::json;

const HELP: &str = "demolens-verify <desktop|render-agent> <windows-x86_64|windows-aarch64> <stable|beta|nightly> INSTALLED_VERSION MANIFEST SIGNATURE ARTIFACT [--stage DESTINATION]\nSet DEMOLENS_UPDATE_PUBLIC_KEY_HEX from a trusted source. Stage into an existing private directory.";

fn regular(path: &OsStr) -> Result<File> {
    let metadata = fs::symlink_metadata(path)?;
    ensure!(
        metadata.is_file() && !is_link_or_reparse(&metadata),
        "Expected a regular file"
    );
    let mut options = File::options();
    options.read(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        options.custom_flags(libc::O_NOFOLLOW | libc::O_NONBLOCK);
    }
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        const FILE_FLAG_OPEN_REPARSE_POINT: u32 = 0x0020_0000;
        options.custom_flags(FILE_FLAG_OPEN_REPARSE_POINT);
    }
    let file = options.open(path)?;
    let opened = file.metadata()?;
    ensure!(
        opened.is_file() && !is_link_or_reparse(&opened),
        "Expected a regular file"
    );
    Ok(file)
}

fn check() -> Result<()> {
    let args = env::args_os().skip(1).collect::<Vec<_>>();
    if args.len() == 1 && args[0] == "--help" {
        println!("{HELP}");
        return Ok(());
    }
    let (args, destination) = match args.as_slice() {
        [base @ .., flag, destination] if base.len() == 7 && flag == "--stage" => {
            (base, Some(Path::new(destination)))
        }
        args => (args, None),
    };
    let [
        product,
        target,
        channel,
        installed,
        manifest,
        signature,
        artifact,
    ] = args
    else {
        bail!("Invalid arguments. See --help")
    };
    let product = match product.to_str() {
        Some("desktop") => Product::Desktop,
        Some("render-agent") => Product::RenderAgent,
        _ => bail!("Invalid product"),
    };
    let target = match target.to_str() {
        Some("windows-x86_64") => Target::WindowsX86_64,
        Some("windows-aarch64") => Target::WindowsAarch64,
        _ => bail!("Invalid target"),
    };
    let channel = match channel.to_str() {
        Some("stable") => Channel::Stable,
        Some("beta") => Channel::Beta,
        Some("nightly") => Channel::Nightly,
        _ => bail!("Invalid channel"),
    };
    let installed = Version::parse(installed.to_str().context("Invalid version")?)?;
    let mut key = [0_u8; 32];
    hex::decode_to_slice(env::var("DEMOLENS_UPDATE_PUBLIC_KEY_HEX")?, &mut key)?;
    let policy = UpdatePolicy {
        trusted_key: Some(&key),
        product,
        target,
        channel,
        installed_version: &installed,
        now: SystemTime::now().duration_since(UNIX_EPOCH)?.as_secs(),
    };
    if destination.is_some() {
        for input in [manifest, signature, artifact] {
            let path = Path::new(input);
            ensure!(
                !has_reserved_stage_component(path)
                    && !has_reserved_stage_component(&path.canonicalize()?),
                "Reserved staging workspace input"
            );
        }
    }
    let mut sig = Vec::new();
    regular(signature)?.take(65).read_to_end(&mut sig)?;
    let release = verify_manifest(&policy, regular(manifest)?, &sig)?;
    let artifact = regular(artifact)?;
    let mut result = json!({"verified": true, "version": release.version().to_string(), "size_bytes": release.size_bytes()});
    match destination {
        Some(destination) => {
            release.stage_artifact(artifact, destination)?;
            result["staged"] = json!(true);
        }
        None => release.verify_artifact(artifact)?,
    }
    println!("{result}");
    Ok(())
}

fn main() -> ExitCode {
    match check() {
        Ok(()) => ExitCode::SUCCESS,
        Err(_) => {
            // Never echo candidate-controlled text, file paths or configuration.
            println!("{}", json!({"verified": false}));
            ExitCode::FAILURE
        }
    }
}
