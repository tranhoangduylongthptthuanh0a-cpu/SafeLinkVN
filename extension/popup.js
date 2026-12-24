(function () {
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
  const hoverPillEl = document.getElementById("hover-state-pill");
  const hoverHintEl = document.getElementById("hover-hint");
  const modeBtns = Array.from(document.querySelectorAll(".mode-btn"));

  const STORAGE_KEY = "safelink_hover_mode";
  const MODE_META = {
    auto: {
      pill: "Đang bật",
      cls: "pill pill-low",
      hint: "Tự cảnh báo link ngoài có dấu hiệu rủi ro; giữ Alt/Option để soi mọi link.",
    },
    alt: {
      pill: "Chỉ giữ Alt",
      cls: "pill pill-medium",
      hint: "Chỉ kiểm tra khi bạn giữ phím Alt (Option trên Mac) và di chuột vào link.",
    },
    off: {
      pill: "Đang tắt",
      cls: "pill pill-off",
      hint: "Tắt cảnh báo khi di chuột trên web; chỉ kiểm tra khi bạn dán link vào hộp trên.",
    },
  };

  function normalizeMode(mode) {
    return Object.prototype.hasOwnProperty.call(MODE_META, mode) ? mode : "auto";
  }

  function renderHoverMode(mode) {
    const m = normalizeMode(mode);
    const meta = MODE_META[m];
    if (hoverPillEl) {
      hoverPillEl.textContent = meta.pill;
      hoverPillEl.className = meta.cls;
    }
    if (hoverHintEl) hoverHintEl.textContent = meta.hint;
    modeBtns.forEach((btn) => {
      const active = btn.dataset.mode === m;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-checked", active ? "true" : "false");
    });
  }

  function saveLocalMode(mode) {
    try {
      localStorage.setItem(STORAGE_KEY, mode);
    } catch {}
  }

  function loadLocalMode() {
    try {
      return normalizeMode(localStorage.getItem(STORAGE_KEY));
    } catch {
      return "auto";
    }
  }

  renderHoverMode(loadLocalMode());

  try {
    if (typeof chrome !== "undefined" && chrome.runtime && chrome.runtime.sendMessage) {
      chrome.runtime.sendMessage({ type: "get_prefs" }, (resp) => {
        if (chrome.runtime.lastError) return;
        if (resp && resp.hoverMode) {
          const m = normalizeMode(resp.hoverMode);
          saveLocalMode(m);
          renderHoverMode(m);
        }
      });
    }
  } catch {}

  modeBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const m = normalizeMode(btn.dataset.mode);
      renderHoverMode(m);
      saveLocalMode(m);
      try {
        if (typeof chrome !== "undefined" && chrome.runtime && chrome.runtime.sendMessage) {
          chrome.runtime.sendMessage({ type: "set_prefs", hoverMode: m }, () => {
            void chrome.runtime.lastError;
          });
        }
      } catch {}
    });
  });

  if (urlEl) urlEl.focus();

  const NEGATIVE_WEIGHT_COUNT_FEATURES = new Set([
    "hyphen_count",
    "dot_count",
    "subdomain_count",
    "path_length",
    "query_length",
    "query_param_count",
  ]);

  function isCenteringArtifact(item, numMap) {
    if (!item || item.kind !== "feature" || Number(item.contribution) <= 0) return false;
    const entry = numMap.get(item.name);
    if (!entry) return false;
    if (item.name === "is_vn_official_tld" && Number(entry.value) === 0) return true;
    if (item.name === "uses_https" && Number(entry.value) === 1) return true;
    if (item.name === "has_unusual_port" && Number(entry.value) === 0) return true;
    if (NEGATIVE_WEIGHT_COUNT_FEATURES.has(item.name) && Number(entry.z_score) < 0) return true;
    return false;
  }

  function truncateMid(str, maxLen = 30) {
    const s = String(str || "");
    if (s.length <= maxLen) return s;
    const head = Math.max(8, Math.floor((maxLen - 1) * 0.6));
    const tail = Math.max(6, maxLen - 1 - head);
    return `${s.slice(0, head)}…${s.slice(s.length - tail)}`;
  }

  function locateNgramInAnatomy(gram, anatomy) {
    const g = String(gram || "").toLowerCase();
    if (!g || !anatomy) return { part: "chuỗi URL", snippet: "" };
    const checks = [
      ["tên miền gốc", anatomy.registered_domain || ""],
      ["miền con", anatomy.subdomain || ""],
      ["đường dẫn", anatomy.path || ""],
      ["tham số truy vấn", anatomy.query ? `?${anatomy.query}` : ""],
    ];
    for (const [part, raw] of checks) {
      if (raw && raw.toLowerCase().includes(g)) {
        return { part, snippet: truncateMid(raw, 30) };
      }
    }
    if (anatomy.ascii_host && anatomy.ascii_host.toLowerCase().includes(g)) {
      return {
        part: anatomy.is_idn ? "tên miền mã hóa" : "tên miền đầy đủ",
        snippet: truncateMid(anatomy.ascii_host, 30),
      };
    }
    const hostPath = `${anatomy.subdomain ? `${anatomy.subdomain}.` : ""}${anatomy.registered_domain || ""}${anatomy.path || ""}`;
    if (hostPath && hostPath.toLowerCase().includes(g)) {
      return { part: "phần nối tên miền – đường dẫn", snippet: truncateMid(hostPath, 30) };
    }
    return { part: "chuỗi URL", snippet: "" };
  }

  function collectPositiveNgrams(res, minContrib = 0.08, limit = 3) {
    const zbb = res.zero_blackbox || {};
    const seen = new Set();
    const out = [];
    for (const f of zbb.top_risk_factors || []) {
      if (f.kind === "ngram" && Number(f.contribution) >= minContrib && !seen.has(f.name)) {
        seen.add(f.name);
        out.push(f.name);
        if (out.length >= limit) return out;
      }
    }
    for (const g of res.suspicious_ngrams || []) {
      if (Number(g.contribution) >= minContrib && !seen.has(g.ngram)) {
        seen.add(g.ngram);
        out.push(g.ngram);
        if (out.length >= limit) return out;
      }
    }
    return out;
  }

  function formatGroupedNgrams(grams, anatomy) {
    const groups = new Map();
    grams.forEach((gram) => {
      const loc = locateNgramInAnatomy(gram, anatomy);
      const key = `${loc.part}|${loc.snippet}`;
      if (!groups.has(key)) groups.set(key, { loc, list: [] });
      groups.get(key).list.push(`"${gram}"`);
    });
    const partsList = Array.from(groups.values()).map(({ loc, list }) =>
      loc.snippet
        ? `${loc.part} "${loc.snippet}" (cụm ${list.join(", ")})`
        : `${loc.part} (cụm ${list.join(", ")})`
    );
    return partsList.length > 1
      ? `${partsList.slice(0, -1).join(", ")} và ${partsList[partsList.length - 1]}`
      : partsList[0];
  }

  function describeStatisticalDrivers(res) {
    const zbb = res.zero_blackbox || {};
    const numMap = new Map((zbb.all_numeric_contributions || []).map((e) => [e.feature, e]));
    const grams = collectPositiveNgrams(res, 0.08, 3);
    if (grams.length) {
      return `Điểm tăng chủ yếu do mẫu chuỗi trong ${formatGroupedNgrams(grams, res.anatomy)} xuất hiện nhiều ở nhóm URL lừa đảo trong dữ liệu huấn luyện.`;
    }
    const realNum = (zbb.top_risk_factors || []).filter(
      (f) => f.kind === "feature" && !isCenteringArtifact(f, numMap) && Number(f.contribution) >= 0.15
    );
    if (realNum.length) {
      return "Điểm tăng chủ yếu do đặc điểm thống kê độ dài/độ ngẫu nhiên của chuỗi URL và mốc nền của mô hình, chưa có bằng chứng giả mạo trực tiếp.";
    }
    return "Điểm tăng chủ yếu do mốc nền thống kê của mô hình và phân bố dữ liệu huấn luyện, chưa có bằng chứng giả mạo trực tiếp.";
  }

  let model = null;
  let modelFailed = false;
  const modelPromise = fetch(chrome.runtime.getURL("model_weights.json"))
    .then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      return r.json();
    })
    .then((data) => {
      model = data;
      return data;
    })
    .catch(() => {
      modelFailed = true;
      statusEl.textContent = "Lỗi nạp trọng số";
      statusEl.className = "pill pill-high";
      checkBtn.disabled = true;
      return null;
    });

  async function ensureModel() {
    if (model) return model;
    if (modelFailed) return null;
    return modelPromise;
  }

  let isLoading = false;

  function setLoading(loading) {
    isLoading = loading;
    checkBtn.classList.toggle("is-loading", loading);
    checkBtn.disabled = loading || modelFailed;
    checkBtn.setAttribute("aria-busy", loading ? "true" : "false");
    checkBtn.textContent = loading ? "Đang phân tích…" : "Phân tích ngay";
  }

  function nextFrame() {
    return new Promise((resolve) => requestAnimationFrame(() => setTimeout(resolve, 0)));
  }

  function showResultBox() {
    resBox.hidden = false;
    resBox.classList.remove("is-anim");
    void resBox.offsetWidth;
    resBox.classList.add("is-anim");
  }

  async function runCheck() {
    if (isLoading) return;
    setLoading(true);
    const tStart = performance.now();
    try {
      listEl.replaceChildren();
      await nextFrame();
      const activeModel = await ensureModel();
      if (!activeModel) {
        badgeEl.className = "pill pill-high";
        badgeEl.textContent = "LỖI HỆ THỐNG";
        domEl.textContent = "";
        lblEl.textContent = "Không nạp được trọng số cục bộ.";
        scEl.textContent = "";
        showResultBox();
        return;
      }
      const res = window.SafeLinkEngine.analyzeUrl(urlEl.value, activeModel);
      const waitMs = Math.max(0, 120 - (performance.now() - tStart));
      if (waitMs > 0) await new Promise((resolve) => setTimeout(resolve, waitMs));
      badgeEl.className = `pill pill-${res.risk_level}`;
      badgeEl.textContent =
        res.risk_level === "high" ? "NGUY CƠ CAO" : res.risk_level === "low" ? "AN TOÀN" : "CẦN KIỂM TRA THÊM";
      domEl.textContent = `Tên miền gốc: ${res.registered_domain}`;
      lblEl.textContent = res.risk_label;
      scEl.textContent = res.opaque_shortener
        ? `Trạng thái: Ẩn tên miền đích · Tốc độ: ${res.latency_ms} ms`
        : `Điểm nguy cơ: ${(res.hybrid_score * 100).toFixed(1)}% · Tốc độ: ${res.latency_ms} ms`;
      const items = [];
      const pushUnique = (txt) => {
        if (txt && !items.includes(txt)) items.push(txt);
      };
      const hasBrandNote = Boolean(res.anatomy && res.anatomy.brand_note);
      if (hasBrandNote) {
        pushUnique(`Cảnh báo giả mạo: ${res.anatomy.brand_note}`);
      }
      const allSignals = res.signals || [];
      const riskSignals = allSignals.filter((s) => s.level === "high" || s.level === "medium");
      const infoSignals = allSignals.filter((s) => s.level !== "high" && s.level !== "medium");
      const isShortener = allSignals.some((s) => (s.text || "").includes("rút gọn URL"));

      if (res.risk_level === "high" || res.risk_level === "medium") {
        if (riskSignals.length > 0 || hasBrandNote) {
          riskSignals.slice(0, 3).forEach((s) => pushUnique(s.text));
          if ((!isShortener || res.risk_level === "high") && items.length < 4) {
            const grams = collectPositiveNgrams(res, 0.08, 3);
            if (grams.length) {
              pushUnique(`Mẫu chuỗi cần lưu ý trong ${formatGroupedNgrams(grams, res.anatomy)}.`);
            }
          }
          if (items.length < 4) {
            infoSignals.forEach((s) => {
              if (items.length < 4) pushUnique(s.text);
            });
          }
        } else {
          pushUnique("Không phát hiện dấu hiệu giả mạo thương hiệu hay từ khóa lừa đảo rõ rệt.");
          pushUnique(describeStatisticalDrivers(res));
          pushUnique("Hệ thống chỉ đọc chuỗi URL nên có thể báo nhầm với trang hợp pháp — hãy kiểm tra nguồn gửi và tên miền gốc.");
        }
      } else {
        const officialInfo = infoSignals.find((s) => (s.text || "").includes(".gov.vn"));
        if (officialInfo) pushUnique(officialInfo.text);
        pushUnique("Không phát hiện dấu hiệu giả mạo thương hiệu trong cấu trúc tên miền.");
        if (riskSignals.length > 0) {
          pushUnique("Đường dẫn có từ khóa nhạy cảm nhưng tổng điểm cấu trúc vẫn ở mức an toàn.");
        }
        const safeGrams = (res.safe_ngrams || [])
          .filter((g) => Number(g.contribution) <= -0.1)
          .slice(0, 3)
          .map((g) => `"${g.ngram}"`);
        if (safeGrams.length) {
          pushUnique(`Mẫu chuỗi quen thuộc theo hướng an toàn: ${safeGrams.join(", ")}.`);
        }
        if (items.length < 3) {
          pushUnique("Vẫn nên kiểm tra kỹ tên miền gốc trước khi đăng nhập hoặc nhập OTP.");
        }
      }
      const displayItems = items.length ? items.slice(0, 4) : (res.reasons || []).slice(0, 3);
      displayItems.forEach((txt) => {
        const li = document.createElement("li");
        li.textContent = txt;
        listEl.appendChild(li);
      });
      showResultBox();
    } catch (e) {
      badgeEl.className = "pill pill-high";
      badgeEl.textContent = "LỖI ĐẦU VÀO";
      domEl.textContent = "";
      lblEl.textContent = e.message;
      scEl.textContent = "";
      showResultBox();
    } finally {
      setLoading(false);
    }
  }

  checkBtn.addEventListener("click", runCheck);
  clearBtn.addEventListener("click", () => {
    urlEl.value = "";
    resBox.hidden = true;
    urlEl.focus();
  });
  urlEl.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" && !checkBtn.disabled) {
      ev.preventDefault();
      runCheck();
    }
  });
})();
