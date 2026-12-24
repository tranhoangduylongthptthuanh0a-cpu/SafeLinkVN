/**
 * SafeLink VN Manifest V3 Content Script — Offline hover preview on http(s) links.
 * Strictly zero network requests; uses local safelink_engine.js + packaged weights.
 */
(function () {
  if (typeof window.SafeLinkEngine === "undefined" || typeof chrome === "undefined" || !chrome.runtime) {
    return;
  }

  let cachedModel = null;
  let loadingPromise = null;
  let tooltipEl = null;
  let hoverTimer = null;
  let activeAnchor = null;
  let cachedPageHost = null;
  let cachedPageDomain = "";
  let hoverMode = "auto";
  const VALID_MODES = new Set(["auto", "alt", "off"]);

  function ensureModel() {
    if (cachedModel) return Promise.resolve(cachedModel);
    if (!loadingPromise) {
      loadingPromise = fetch(chrome.runtime.getURL("model_weights.json"))
        .then((r) => r.json())
        .then((data) => {
          cachedModel = data;
          return data;
        })
        .catch(() => null);
    }
    return loadingPromise;
  }

  function getCurrentRegisteredDomain(model) {
    const pageHost = window.location.hostname || "";
    if (pageHost === cachedPageHost) {
      return cachedPageDomain;
    }
    cachedPageHost = pageHost;
    cachedPageDomain = "";
    if (!/^https?:$/i.test(window.location.protocol || "")) {
      return "";
    }
    try {
      const info = window.SafeLinkEngine.extractFeatures(window.location.href, model);
      cachedPageDomain = (info && info.registeredDomain) || "";
    } catch {
      cachedPageDomain = "";
    }
    return cachedPageDomain;
  }

  function ensureTooltip() {
    if (tooltipEl) return tooltipEl;
    tooltipEl = document.createElement("div");
    tooltipEl.id = "safelink-vn-hover-tip";
    Object.assign(tooltipEl.style, {
      position: "fixed",
      zIndex: "2147483647",
      pointerEvents: "none",
      padding: "7px 11px",
      borderRadius: "10px",
      fontFamily: "system-ui, -apple-system, sans-serif",
      fontSize: "12px",
      lineHeight: "1.45",
      boxShadow: "0 6px 18px rgba(15,23,42,0.18)",
      maxWidth: "490px",
      display: "none",
      border: "1px solid #cbd5e1",
    });
    document.documentElement.appendChild(tooltipEl);
    return tooltipEl;
  }

  function hideTip() {
    if (tooltipEl) tooltipEl.style.display = "none";
  }

  function clearHover() {
    if (hoverTimer !== null) {
      clearTimeout(hoverTimer);
      hoverTimer = null;
    }
    activeAnchor = null;
    hideTip();
  }

  function applyHoverMode(nextMode) {
    if (!VALID_MODES.has(nextMode)) return;
    hoverMode = nextMode;
    if (hoverMode === "off" || hoverMode === "alt") {
      clearHover();
    }
  }

  try {
    chrome.runtime.sendMessage({ type: "get_prefs" }, (resp) => {
      if (chrome.runtime.lastError) return;
      if (resp && VALID_MODES.has(resp.hoverMode)) {
        applyHoverMode(resp.hoverMode);
      }
    });
  } catch {}

  try {
    chrome.runtime.onMessage.addListener((msg) => {
      if (msg && msg.type === "safelink_prefs_updated" && VALID_MODES.has(msg.hoverMode)) {
        applyHoverMode(msg.hoverMode);
      }
    });
  } catch {}

  document.addEventListener("mouseover", (ev) => {
    if (hoverMode === "off") return;
    if (hoverMode === "alt" && !ev.altKey) return;

    const anchor = ev.target && ev.target.closest ? ev.target.closest("a[href]") : null;
    if (!anchor) return;
    if (anchor === activeAnchor && !ev.altKey) return;

    const href = anchor.href || "";
    if (!/^https?:\/\//i.test(href)) {
      clearHover();
      return;
    }

    clearHover();
    activeAnchor = anchor;
    const forceInspect = Boolean(ev.altKey);
    const clientX = ev.clientX;
    const clientY = ev.clientY;
    const delayMs = forceInspect ? 80 : 250;

    hoverTimer = setTimeout(async () => {
      hoverTimer = null;
      if (activeAnchor !== anchor) return;

      const model = await ensureModel();
      if (!model || activeAnchor !== anchor) return;

      try {
        const res = window.SafeLinkEngine.analyzeUrl(href, model);
        const hasStructuralRisk =
          Boolean(res.anatomy && res.anatomy.brand_note) ||
          (res.signals || []).some((s) => s.level === "high" || s.level === "medium");

        if (!forceInspect) {
          const currentDomain = getCurrentRegisteredDomain(model);
          if (currentDomain && res.registered_domain === currentDomain) {
            hideTip();
            return;
          }
          if (!(hasStructuralRisk && (res.risk_level === "high" || res.risk_level === "medium"))) {
            hideTip();
            return;
          }
        }

        const tip = ensureTooltip();
        const palette =
          res.risk_level === "high"
            ? {
                bg: "#fee2e2",
                fg: "#991b1b",
                bd: "#fca5a5",
                tag: hasStructuralRisk ? "NGUY CƠ CAO" : "NGUY CƠ CAO · MẪU THỐNG KÊ",
              }
            : res.risk_level === "low"
              ? { bg: "#dcfce7", fg: "#166534", bd: "#6ee7b7", tag: "AN TOÀN" }
              : { bg: "#fef3c7", fg: "#92400e", bd: "#fcd34d", tag: "CẦN KIỂM TRA THÊM" };
        tip.style.background = palette.bg;
        tip.style.color = palette.fg;
        tip.style.borderColor = palette.bd;
        const homoTag = res.anatomy && res.anatomy.has_homoglyph ? " · Cảnh báo ký tự đồng hình" : "";
        tip.textContent = res.opaque_shortener
          ? `SafeLink VN [CẦN KIỂM TRA THÊM] · Đường dẫn rút gọn (${res.registered_domain}) · Ẩn tên miền đích`
          : `SafeLink VN [${palette.tag}${homoTag}] · Tên miền gốc: ${res.registered_domain} · Nguy cơ ${(res.hybrid_score * 100).toFixed(1)}%`;
        tip.style.left = `${Math.max(8, Math.min(window.innerWidth - 500, clientX + 12))}px`;
        tip.style.top = `${Math.max(8, Math.min(window.innerHeight - 64, clientY + 14))}px`;
        tip.style.display = "block";
      } catch {
        hideTip();
      }
    }, delayMs);
  });

  document.addEventListener("mouseout", (ev) => {
    const anchor = ev.target && ev.target.closest ? ev.target.closest("a[href]") : null;
    if (!anchor || anchor !== activeAnchor) return;
    if (ev.relatedTarget && anchor.contains(ev.relatedTarget)) return;
    clearHover();
  });

  document.addEventListener("scroll", clearHover, { passive: true });
  document.addEventListener("click", clearHover);
})();
