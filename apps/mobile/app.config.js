const { withReleaseIdentifiers } = require("./release-config.cjs");

module.exports = ({ config }) => withReleaseIdentifiers(config, process.env);
