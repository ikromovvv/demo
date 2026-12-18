const fields = {
  DEMOLENS_ANDROID_PACKAGE: /^[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+$/,
  DEMOLENS_IOS_BUNDLE_IDENTIFIER: /^[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$/,
  DEMOLENS_EAS_PROJECT_ID: /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i,
};

function readReleaseIdentifiers(env) {
  const errors = Object.entries(fields).flatMap(([name, pattern]) => {
    const value = env[name];
    if (!value) return [`Missing ${name}`];
    if (value !== value.trim() || !pattern.test(value)) return [`Invalid ${name}`];
    return [];
  });
  if (errors.length) throw new Error(errors.join("\n"));
  return {
    androidPackage: env.DEMOLENS_ANDROID_PACKAGE,
    iosBundleIdentifier: env.DEMOLENS_IOS_BUNDLE_IDENTIFIER,
    easProjectId: env.DEMOLENS_EAS_PROJECT_ID,
  };
}

function isReleaseMode(env) {
  const mode = env.DEMOLENS_MOBILE_RELEASE;
  if (mode === undefined || mode === "" || mode === "0") return false;
  if (mode === "1") return true;
  throw new Error("Set DEMOLENS_MOBILE_RELEASE to 0 or 1.");
}

function withReleaseIdentifiers(config, env) {
  if (!isReleaseMode(env)) return config;
  const ids = readReleaseIdentifiers(env);
  return {
    ...config,
    android: { ...config.android, package: ids.androidPackage },
    ios: { ...config.ios, bundleIdentifier: ids.iosBundleIdentifier },
    extra: {
      ...config.extra,
      eas: { ...config.extra?.eas, projectId: ids.easProjectId },
    },
  };
}

module.exports = { readReleaseIdentifiers, withReleaseIdentifiers };

if (require.main === module) {
  try {
    isReleaseMode(process.env);
    readReleaseIdentifiers(process.env);
    console.log("Mobile release identifiers are configured.");
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
  }
}
