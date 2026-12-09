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
      (res.reasons || []).slice(0, 3).forEach((txt) => {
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
