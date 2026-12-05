const { withInfoPlist } = require('expo/config-plugins');

module.exports = (config) =>
  withInfoPlist(config, (result) => {
    delete result.modResults.NSCameraUsageDescription;
    return result;
  });
