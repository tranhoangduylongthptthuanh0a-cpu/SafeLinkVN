(async function () {
  const statusEl = document.getElementById("ext-status");
  const urlEl = document.getElementById("ext-url");
  const checkBtn = document.getElementById("ext-check");
  const resBox = document.getElementById("ext-result");
  const badgeEl = document.getElementById("ext-badge");
  const domEl = document.getElementById("ext-domain");
  const lblEl = document.getElementById("ext-label");
  const scEl = document.getElementById("ext-score");
  const listEl = document.getElementById("ext-reasons");

  let model = null;
  try {
    const resp = await fetch(chrome.runtime.getURL("model_weights.json"));
    model = await resp.json();
    statusEl.textContent = "Sẵn sàng (Offline)";
    statusEl.className = "pill pill-low";
    checkBtn.disabled = false;
  } catch (err) {
    statusEl.textContent = "Lỗi nạp trọng số";
    statusEl.className = "pill pill-high";
    return;
  }

  checkBtn.addEventListener("click", () => {
    listEl.replaceChildren();
    try {
      const res = window.SafeLinkEngine.analyzeUrl(urlEl.value, model);
      badgeEl.className = `pill pill-${res.risk_level}`;
      badgeEl.textContent =
        res.risk_level === "high" ? "NGUY CƠ CAO" : res.risk_level === "low" ? "NGUY CƠ THẤP" : "CẦN KIỂM TRA THÊM";
      domEl.textContent = `eTLD+1: ${res.registered_domain}`;
      lblEl.textContent = res.risk_label;
      scEl.textContent = `Hybrid: ${(res.hybrid_score * 100).toFixed(1)}% · Thời gian: ${res.latency_ms} ms`;
      const items = [];
      if (res.anatomy && res.anatomy.brand_note) {
        items.push(`Cảnh báo giả mạo: ${res.anatomy.brand_note}`);
      }
      const zbb = res.zero_blackbox || {};
      const factors =
        res.risk_level === "low" ? zbb.top_safe_factors || [] : zbb.top_risk_factors || [];
      factors.slice(0, 2).forEach((f) => {
        const sign = f.contribution >= 0 ? "+" : "−";
        items.push(`Đóng góp ${sign}${Math.abs(f.contribution).toFixed(2)}: ${f.label}`);
      });
      (res.signals || []).slice(0, 2).forEach((s) => {
        if (!items.includes(s.text)) items.push(s.text);
      });
      const displayItems = items.length ? items.slice(0, 4) : (res.reasons || []).slice(0, 3);
      displayItems.forEach((txt) => {
        const li = document.createElement("li");
        li.textContent = txt;
        listEl.appendChild(li);
      });
      resBox.hidden = false;
    } catch (e) {
      badgeEl.className = "pill pill-high";
      badgeEl.textContent = "LỖI ĐẦU VÀO";
      domEl.textContent = "";
      lblEl.textContent = e.message;
      scEl.textContent = "";
      resBox.hidden = false;
    }
  });
})();
