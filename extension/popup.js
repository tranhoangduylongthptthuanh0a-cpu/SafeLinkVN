(async function () {
  const statusEl = document.getElementById("ext-status");
  const urlEl = document.getElementById("ext-url");
  const checkBtn = document.getElementById("ext-check");
  const clearBtn = document.getElementById("ext-clear");
  const resBox = document.getElementById("ext-result");
  const badgeEl = document.getElementById("ext-badge");
  const domEl = document.getElementById("ext-domain");
  const lblEl = document.getElementById("ext-label");
  const scEl = document.getElementById("ext-score");
  const listEl = document.getElementById("ext-reasons");

  const BINARY_STATE_LABELS = {
    uses_https: ["Không dùng kết nối mã hóa HTTPS", "Có dùng kết nối mã hóa HTTPS"],
    host_is_ip: ["Không dùng địa chỉ IP trực tiếp", "Dùng trực tiếp địa chỉ IP thay tên miền"],
    has_punycode: ["Không dùng mã hóa tên miền quốc tế", "Có mã hóa tên miền quốc tế (Punycode)"],
    has_suspicious_word: ["Không chứa từ khóa nhạy cảm tiếng Anh", "Chứa từ khóa nhạy cảm tiếng Anh"],
    uses_shortener: ["Không dùng dịch vụ rút gọn liên kết", "Dùng dịch vụ rút gọn liên kết"],
    has_unusual_port: ["Không dùng cổng mạng bất thường", "Có cổng mạng khác 80/443"],
    has_vn_suspicious_word: ["Không chứa từ khóa lừa đảo tiếng Việt", "Chứa từ khóa lừa đảo tiếng Việt"],
    is_vn_official_tld: ["Không thuộc hậu tố .gov.vn / .edu.vn", "Thuộc hậu tố chính thức .gov.vn / .edu.vn"],
    brand_in_host_wrong_domain: ["Tên miền không mạo danh thương hiệu VN", "Tên miền chứa tên thương hiệu ngoài miền chính thức"],
    brand_in_path_with_action: ["Đường dẫn không gài thương hiệu kèm hành động", "Đường dẫn chứa thương hiệu kèm từ khóa xác minh"],
    fake_gov_edu_pattern: ["Không có mẫu giả mạo gov.vn / dichvucong", "Chứa mẫu giả mạo cơ quan nhà nước / giáo dục"],
  };

  function formatFactorLabel(f) {
    if (f.kind === "feature" && BINARY_STATE_LABELS[f.name]) {
      const isZero = /^x=0(?:\.0+)?\b/.test(f.detail || "");
      return BINARY_STATE_LABELS[f.name][isZero ? 0 : 1];
    }
    return f.label;
  }

  let model = null;
  try {
    const resp = await fetch(chrome.runtime.getURL("model_weights.json"));
    model = await resp.json();
    statusEl.textContent = "Ngoại tuyến · Sẵn sàng";
    statusEl.className = "pill pill-low";
    checkBtn.disabled = false;
  } catch {
    statusEl.textContent = "Lỗi nạp trọng số";
    statusEl.className = "pill pill-high";
    return;
  }

  function runCheck() {
    listEl.replaceChildren();
    try {
      const res = window.SafeLinkEngine.analyzeUrl(urlEl.value, model);
      badgeEl.className = `pill pill-${res.risk_level}`;
      badgeEl.textContent =
        res.risk_level === "high" ? "NGUY CƠ CAO" : res.risk_level === "low" ? "NGUY CƠ THẤP" : "CẦN KIỂM TRA THÊM";
      domEl.textContent = `Tên miền gốc: ${res.registered_domain}`;
      lblEl.textContent = res.risk_label;
      scEl.textContent = `Điểm nguy cơ: ${(res.hybrid_score * 100).toFixed(1)}% · Tốc độ: ${res.latency_ms} ms`;
      const items = [];
      if (res.anatomy && res.anatomy.brand_note) {
        items.push(`Cảnh báo giả mạo: ${res.anatomy.brand_note}`);
      }
      const zbb = res.zero_blackbox || {};
      const factors =
        res.risk_level === "low" ? zbb.top_safe_factors || [] : zbb.top_risk_factors || [];
      factors.slice(0, 2).forEach((f) => {
        const sign = f.contribution >= 0 ? "+" : "−";
        items.push(`Tác động ${sign}${Math.abs(f.contribution).toFixed(2)}: ${formatFactorLabel(f)}`);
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
  }

  checkBtn.addEventListener("click", runCheck);
  clearBtn.addEventListener("click", () => {
    urlEl.value = "";
    resBox.hidden = true;
    urlEl.focus();
  });
  urlEl.addEventListener("keydown", (ev) => {
    if ((ev.ctrlKey || ev.metaKey || ev.key === "Enter") && !checkBtn.disabled && ev.key === "Enter") {
      ev.preventDefault();
      runCheck();
    }
  });
})();
