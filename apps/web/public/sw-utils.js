// Shared by sw.js (via importScripts) and the unit test (via module.exports).
function isSameOrigin(url, origin) {
  if (typeof url !== "string") return false;
  try {
    return new URL(url, origin).origin === origin;
  } catch {
    return false;
  }
}
if (typeof module !== "undefined") module.exports = { isSameOrigin };
