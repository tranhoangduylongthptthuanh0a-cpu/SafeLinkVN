/**
 * SafeLink VN Manifest V3 Content Script — Offline hover preview on http(s) links.
 * Strictly zero network requests; uses local safelink_engine.js + packaged model_weights.json.
 */
(function () {
  if (typeof window.SafeLinkEngine === "undefined" || typeof chrome === "undefined" || !chrome.runtime) {
    return;
  }

  let cachedModel = null;
  let loadingPromise = null;
  let tooltipEl = null;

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

  function ensureTooltip() {
    if (tooltipEl) return tooltipEl;
    tooltipEl = document.createElement("div");
    tooltipEl.id = "safelink-vn-hover-tip";
    Object.assign(tooltipEl.style, {
      position: "fixed",
      zIndex: "2147483647",
      pointerEvents: "none",
      padding: "6px 10px",
      borderRadius: "8px",
      fontFamily: "system-ui, -apple-system, sans-serif",
      fontSize: "12px",
      lineHeight: "1.4",
      boxShadow: "0 4px 14px rgba(15,23,42,0.18)",
      maxWidth: "320px",
      display: "none",
      border: "1px solid #cbd5e1",
    });
    document.documentElement.appendChild(tooltipEl);
    return tooltipEl;
  }

  function hideTip() {
    if (tooltipEl) tooltipEl.style.display = "none";
  }

  document.addEventListener("mouseover", async (ev) => {
    const anchor = ev.target && ev.target.closest ? ev.target.closest("a[href]") : null;
    if (!anchor) return;
    const href = anchor.href || "";
    if (!/^https?:\/\//i.test(href)) return;

    const model = await ensureModel();
    if (!model) return;

    try {
      const res = window.SafeLinkEngine.analyzeUrl(href, model);
      const tip = ensureTooltip();
      const palette =
        res.risk_level === "high"
          ? { bg: "#fee2e2", fg: "#991b1b", bd: "#fca5a5", tag: "NGUY CƠ CAO" }
          : res.risk_level === "low"
            ? { bg: "#dcfce7", fg: "#166534", bd: "#6ee7b7", tag: "NGUY CƠ THẤP" }
            : { bg: "#fef3c7", fg: "#92400e", bd: "#fcd34d", tag: "CẦN KIỂM TRA THÊM" };
      tip.style.background = palette.bg;
      tip.style.color = palette.fg;
      tip.style.borderColor = palette.bd;
      const homoTag = res.anatomy && res.anatomy.has_homoglyph ? " · ⚠ Homoglyph" : "";
      tip.textContent = `SafeLink VN [${palette.tag}${homoTag}] · eTLD+1: ${res.registered_domain} · Hybrid ${(res.hybrid_score * 100).toFixed(0)}%`;
      tip.style.left = `${Math.min(window.innerWidth - 340, ev.clientX + 12)}px`;
      tip.style.top = `${Math.min(window.innerHeight - 60, ev.clientY + 14)}px`;
      tip.style.display = "block";
    } catch {
      hideTip();
    }
  });

  document.addEventListener("mouseout", (ev) => {
    if (ev.target && ev.target.closest && ev.target.closest("a[href]")) {
      hideTip();
    }
  });
})();
