/**
 * SafeLink VN Manifest V3 Service Worker (zero permissions).
 * Persists hover preview mode in Cache API and broadcasts updates to open tabs.
 */
const PREFS_CACHE_NAME = "safelink-vn-prefs-v1";
const PREFS_URL = "https://safelink-vn.local/prefs.json";
const VALID_MODES = new Set(["auto", "alt", "off"]);

let cachedHoverMode = null;

async function readHoverMode() {
  if (cachedHoverMode && VALID_MODES.has(cachedHoverMode)) {
    return cachedHoverMode;
  }
  try {
    const cache = await caches.open(PREFS_CACHE_NAME);
    const resp = await cache.match(PREFS_URL);
    if (resp) {
      const data = await resp.json();
      if (data && VALID_MODES.has(data.hoverMode)) {
        cachedHoverMode = data.hoverMode;
        return cachedHoverMode;
      }
    }
  } catch {
    // Fallback to default when Cache API is unavailable.
  }
  cachedHoverMode = "auto";
  return cachedHoverMode;
}

async function writeHoverMode(mode) {
  const normalized = VALID_MODES.has(mode) ? mode : "auto";
  cachedHoverMode = normalized;
  try {
    const cache = await caches.open(PREFS_CACHE_NAME);
    await cache.put(
      PREFS_URL,
      new Response(JSON.stringify({ hoverMode: normalized }), {
        headers: { "Content-Type": "application/json" },
      })
    );
  } catch {
    // Keep in-memory state even if Cache API write fails.
  }
  return normalized;
}

function broadcastHoverMode(hoverMode) {
  if (!chrome.tabs || !chrome.tabs.query) return;
  chrome.tabs.query({}, (tabs) => {
    if (chrome.runtime.lastError || !Array.isArray(tabs)) return;
    tabs.forEach((tab) => {
      if (tab && typeof tab.id === "number") {
        chrome.tabs.sendMessage(tab.id, { type: "safelink_prefs_updated", hoverMode }).catch(() => {});
      }
    });
  });
}

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (!msg || typeof msg !== "object") return false;

  if (msg.type === "get_prefs") {
    readHoverMode().then((hoverMode) => sendResponse({ hoverMode }));
    return true;
  }

  if (msg.type === "set_prefs") {
    writeHoverMode(msg.hoverMode).then((hoverMode) => {
      broadcastHoverMode(hoverMode);
      sendResponse({ ok: true, hoverMode });
    });
    return true;
  }

  return false;
});
