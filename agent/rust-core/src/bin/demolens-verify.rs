//! Offline checks only. No installer, network client or queue is initialized.
use std::env;
use std::ffi::OsStr;
use std::fs::{self, File};
use std::io::Read;
use std::process::ExitCode;
use std::time::{SystemTime, UNIX_EPOCH};

use anyhow::{Context, Result, bail, ensure};
use demolens_core::update::{Channel, Product, Target, UpdatePolicy, verify_manifest};
use semver::Version;
use serde_json::json;

const HELP: &str = "demolens-verify <desktop|render-agent> <windows-x86_64|windows-aarch64> <stable|beta|nightly> INSTALLED_VERSION MANIFEST SIGNATURE ARTIFACT\nSet DEMOLENS_UPDATE_PUBLIC_KEY_HEX from a trusted source. Offline verification only.";

fn regular(path: &OsStr) -> Result<File> {
    ensure!(
        fs::symlink_metadata(path)?.is_file(),
        "Expected a regular file"
    );
    let file = File::open(path)?;
    ensure!(file.metadata()?.is_file(), "Expected a regular file");
    Ok(file)
}

fn check() -> Result<()> {
    let args = env::args_os().skip(1).collect::<Vec<_>>();
    if args.len() == 1 && args[0] == "--help" {
        println!("{HELP}");
        return Ok(());
    }
    let [
        product,
        target,
        channel,
        installed,
        manifest,
        signature,
        artifact,
    ] = args.as_slice()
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
    let mut sig = Vec::new();
    regular(signature)?.take(65).read_to_end(&mut sig)?;
    let release = verify_manifest(&policy, regular(manifest)?, &sig)?;
    release.verify_artifact(regular(artifact)?)?;
    println!(
        "{}",
        json!({"verified": true, "version": release.version().to_string(), "size_bytes": release.size_bytes()})
    );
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
