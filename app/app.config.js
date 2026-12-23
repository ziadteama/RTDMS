// Push alerts need the Firebase Android config. It stays out of this public repository: point
// GOOGLE_SERVICES_JSON at it, or keep it in ~/.config/sahi/. Without it the app builds and says
// that app alerts are not available.
const { existsSync } = require('fs');
const { homedir } = require('os');

module.exports = ({ config }) => {
  const file = process.env.GOOGLE_SERVICES_JSON ?? `${homedir()}/.config/sahi/google-services.json`;
  return existsSync(file) ? { ...config, android: { ...config.android, googleServicesFile: file } } : config;
};
