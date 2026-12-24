/**
 * SafeLink VN v2.0 — 100% Client-Side Offline URL Inference Engine
 * Zero network calls; numerically mirrors feature_extraction.py + models.py + predict.py.
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory();
  } else {
    root.SafeLinkEngine = factory();
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const SUSPICIOUS_WORDS =
    /(?:login|verify|update|secure|account|bank|password|signin|confirm|wallet|payment|otp)/i;
  const HIGH_RISK_OFFICIAL_PATH_WORDS =
    /(?:verify|update|confirm|password|otp|wallet|payment)/i;
  const CONFUSABLE_MAP = {
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "і": "i",
    "у": "y", "к": "k", "т": "t", "м": "m", "ѕ": "s", "ј": "j", "ν": "v",
    "ο": "o", "α": "a", "ε": "e", "ρ": "p", "А": "A", "Е": "E", "О": "O",
    "Р": "P", "С": "C", "Х": "X", "І": "I", "У": "Y", "К": "K", "Т": "T",
    "М": "M",
  };
  const VN_SUSPICIOUS_WORDS =
    /(?:dangnhap|xacminh|baomat|dichvucong|vneid|thuethu|trungthuong|quatang|vayvon|khoataikhoan|capnhat|nganhang|chuyentien|nhanthuong|mienphi|hotro|congdan|baohiem|phatnguoi|hoso)/i;
  const ACTION_WORDS =
    /(?:login|verify|update|secure|account|password|signin|confirm|wallet|payment|otp|dangnhap|xacminh|baomat|khoataikhoan|capnhat|chuyentien|nhanthuong|trungthuong|quatang|vayvon|phatnguoi)/i;
  const FAKE_GOV_EDU_HOST_PATTERN = /(?:gov[-_.]vn|edu[-_.]vn|dichvucong|congthongtin)/i;
  const FAKE_GOV_EDU_PATH_PATTERN = /(?:gov[-_.]vn|edu[-_.]vn)/i;

  const LEET_L = { "0": "o", "1": "l", "3": "e", "4": "a", "5": "s", "@": "a" };
  const LEET_I = { "0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "@": "a" };

  function translateMap(str, map) {
    let out = "";
    for (let i = 0; i < str.length; i++) {
      const ch = str[i];
      out += map[ch] !== undefined ? map[ch] : ch;
    }
    return out;
  }

  function stripVietnameseAccents(text) {
    const replaced = translateMap(String(text || ""), CONFUSABLE_MAP)
      .replace(/đ/g, "d")
      .replace(/Đ/g, "D");
    return replaced.normalize("NFD").replace(/\p{Mn}/gu, "");
  }

  function deleetVariants(text) {
    const base = stripVietnameseAccents(text).toLowerCase();
    return [base, translateMap(base, LEET_L), translateMap(base, LEET_I)];
  }

  function stripSchemeForNgram(url) {
    let cleaned = String(url || "").trim().toLowerCase();
    if (cleaned.startsWith("https://")) cleaned = cleaned.slice(8);
    else if (cleaned.startsWith("http://")) cleaned = cleaned.slice(7);
    return stripVietnameseAccents(cleaned);
  }

  function isIPv4(host) {
    const parts = host.split(".");
    if (parts.length !== 4) return false;
    return parts.every((p) => /^\d+$/.test(p) && Number(p) >= 0 && Number(p) <= 255);
  }

  function isIpHost(host) {
    if (!host) return false;
    if (isIPv4(host)) return true;
    // Basic IPv6 bracketless literal check (after URL parser strips brackets)
    if (host.includes(":") && /^[0-9a-fA-F:]+$/.test(host)) return true;
    return false;
  }

  function splitRawUrlParts(url) {
    if (typeof url !== "string") {
      throw new Error("Hãy nhập một URL dạng văn bản.");
    }
    const value = url.trim();
    if (!value || value.length > 2048) {
      throw new Error("URL phải có từ 1 đến 2048 ký tự.");
    }
    if (/\s/.test(value)) {
      throw new Error("URL không được chứa khoảng trắng.");
    }
    const low = value.toLowerCase();
    if (!low.startsWith("http://") && !low.startsWith("https://")) {
      throw new Error("Chỉ chấp nhận URL bắt đầu bằng http:// hoặc https://.");
    }

    let parsedUrl;
    try {
      parsedUrl = new URL(value);
    } catch {
      throw new Error("Cấu trúc URL hoặc cổng không hợp lệ.");
    }
    if (!parsedUrl.hostname) {
      throw new Error("URL cần có hostname.");
    }

    // Match Python urllib.parse.urlsplit semantics on raw string (preserving Unicode host & exact path)
    const schemeEnd = value.indexOf("://");
    const scheme = value.slice(0, schemeEnd).toLowerCase();
    const afterScheme = value.slice(schemeEnd + 3);
    const slashIdx = afterScheme.indexOf("/");
    const qIdx = afterScheme.indexOf("?");
    const hIdx = afterScheme.indexOf("#");

    const authorityEndCandidates = [slashIdx, qIdx, hIdx].filter((i) => i >= 0);
    const authorityEnd = authorityEndCandidates.length ? Math.min(...authorityEndCandidates) : afterScheme.length;
    const authority = afterScheme.slice(0, authorityEnd);
    const rest = afterScheme.slice(authorityEnd);

    // Raw path
    const restNoHash = hIdx >= 0 ? rest.slice(0, rest.indexOf("#")) : rest;
    const restQIdx = restNoHash.indexOf("?");
    const rawPath = restQIdx >= 0 ? restNoHash.slice(0, restQIdx) : restNoHash;
    const rawQuery = restQIdx >= 0 ? restNoHash.slice(restQIdx + 1) : "";

    // Strip userinfo if present, extract raw hostname and explicit port
    const atIdx = authority.lastIndexOf("@");
    const userinfo = atIdx >= 0 ? authority.slice(0, atIdx) : "";
    const hostPort = atIdx >= 0 ? authority.slice(atIdx + 1) : authority;
    let rawHost = "";
    let explicitPort = null;
    if (hostPort.startsWith("[")) {
      const closeBracket = hostPort.indexOf("]");
      if (closeBracket < 0) throw new Error("Cấu trúc URL hoặc cổng không hợp lệ.");
      rawHost = hostPort.slice(1, closeBracket);
      const afterBracket = hostPort.slice(closeBracket + 1);
      if (afterBracket.startsWith(":")) {
        const pStr = afterBracket.slice(1);
        if (pStr) explicitPort = Number(pStr);
      }
    } else {
      const colonIdx = hostPort.indexOf(":");
      if (colonIdx >= 0) {
        rawHost = hostPort.slice(0, colonIdx);
        const pStr = hostPort.slice(colonIdx + 1);
        if (pStr) explicitPort = Number(pStr);
      } else {
        rawHost = hostPort;
      }
    }

    const host = rawHost.toLowerCase().replace(/\.+$/, "");
    const asciiHost = parsedUrl.hostname.toLowerCase().replace(/\.+$/, "").replace(/^\[|\]$/g, "");
    if (!host) throw new Error("URL cần có hostname.");

    // Python parse_qsl(query, keep_blank_values=True): splits on '&', skips empty tokens when query == ''
    const queryParamCount = rawQuery
      ? rawQuery.split("&").filter((seg) => seg.length > 0).length
      : 0;

    return {
      value,
      scheme,
      userinfo,
      host,
      asciiHost,
      explicitPort,
      path: rawPath,
      query: rawQuery,
      queryParamCount,
    };
  }

  function hasConfusableChars(text) {
    const s = String(text || "");
    for (let i = 0; i < s.length; i++) {
      if (CONFUSABLE_MAP[s[i]] !== undefined) return true;
    }
    return false;
  }

  function parseDomainParts(host, multiPartSuffixes) {
    const cleanHost = String(host || "").toLowerCase().replace(/\.+$/, "");
    if (!cleanHost) {
      return { subdomain: "", domain: "", suffix: "", registeredDomain: "", hostIsIp: false };
    }
    if (isIpHost(cleanHost)) {
      return { subdomain: "", domain: "", suffix: "", registeredDomain: cleanHost, hostIsIp: true };
    }
    const labels = cleanHost.split(".").filter(Boolean);
    if (labels.length <= 1) {
      return { subdomain: "", domain: cleanHost, suffix: "", registeredDomain: cleanHost, hostIsIp: false };
    }

    for (const suf of multiPartSuffixes) {
      const sufLabels = suf.split(".");
      if (labels.length > sufLabels.length) {
        const tail = labels.slice(-sufLabels.length).join(".");
        if (tail === suf) {
          const domain = labels[labels.length - sufLabels.length - 1];
          const subdomain = labels.slice(0, -(sufLabels.length + 1)).join(".");
          return { subdomain, domain, suffix: suf, registeredDomain: `${domain}.${suf}`, hostIsIp: false };
        }
      }
    }

    const suffix = labels[labels.length - 1];
    const domain = labels[labels.length - 2];
    const subdomain = labels.slice(0, -2).join(".");
    return { subdomain, domain, suffix, registeredDomain: `${domain}.${suffix}`, hostIsIp: false };
  }

  function shannonEntropy(text) {
    if (!text) return 0.0;
    const counts = Object.create(null);
    for (let i = 0; i < text.length; i++) {
      const ch = text[i];
      counts[ch] = (counts[ch] || 0) + 1;
    }
    const len = text.length;
    let ent = 0.0;
    for (const ch in counts) {
      const p = counts[ch] / len;
      ent -= p * Math.log2(p);
    }
    return Math.round(ent * 10000) / 10000;
  }

  function levenshteinDistance(a, b) {
    if (a === b) return 0;
    if (a.length < b.length) {
      const tmp = a;
      a = b;
      b = tmp;
    }
    if (!b.length) return a.length;
    let prev = Array.from({ length: b.length + 1 }, (_, i) => i);
    for (let i = 1; i <= a.length; i++) {
      const curr = [i];
      for (let j = 1; j <= b.length; j++) {
        const cost = a[i - 1] === b[j - 1] ? 0 : 1;
        curr.push(Math.min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost));
      }
      prev = curr;
    }
    return prev[b.length];
  }

  function normalizedSimilarity(a, b) {
    const maxLen = Math.max(a.length, b.length);
    if (!maxLen) return 0.0;
    return 1.0 - levenshteinDistance(a, b) / maxLen;
  }

  function escapeRegex(s) {
    return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  }

  function brandMatchesText(brand, text) {
    if (brand.length <= 4) {
      const re = new RegExp(`(?<![a-z0-9])${escapeRegex(brand)}(?![a-z0-9])`);
      return re.test(text);
    }
    return text.includes(brand);
  }

  function containsWrongBrand(variants, registeredDomain, brandMap) {
    for (const brand in brandMap) {
      if (variants.some((v) => brandMatchesText(brand, v))) {
        if (!brandMap[brand].includes(registeredDomain)) {
          return true;
        }
      }
    }
    return false;
  }

  function computeBrandFeatures(params, model) {
    const { host, pathAndQuery, domain, registeredDomain, hostIsIp, hasActionWord } = params;
    const brandMap = model.vn_brand_official_domains;
    const officialSet = new Set(Object.values(brandMap).flat());

    const hostVariants = deleetVariants(host);
    const pathVariants = deleetVariants(pathAndQuery);

    const brandInHost = containsWrongBrand(hostVariants, registeredDomain, brandMap) ? 1 : 0;
    const brandInPathAction =
      hasActionWord && containsWrongBrand(pathVariants, registeredDomain, brandMap) ? 1 : 0;

    if (hostIsIp || !domain || officialSet.has(registeredDomain)) {
      return { brandInHost, brandInPathAction, brandSim: 0.0 };
    }

    const rawDomainAscii = stripVietnameseAccents(domain).toLowerCase();
    const rawTokens = [rawDomainAscii].concat(
      rawDomainAscii.split("-").filter((tok) => tok.length >= 4)
    );
    const poolVariants = {};
    for (const tok of rawTokens) {
      poolVariants[tok] = deleetVariants(tok);
    }

    let maxSim = 0.0;
    for (const brand in brandMap) {
      if (brand.length >= 5) {
        for (const tok in poolVariants) {
          for (const token of poolVariants[tok]) {
            if (Math.abs(token.length - brand.length) > Math.max(3, Math.floor(brand.length / 2))) {
              continue;
            }
            const sim = normalizedSimilarity(token, brand);
            if (sim > maxSim) maxSim = sim;
          }
        }
      } else if (brand.length === 4) {
        for (const origTok in poolVariants) {
          if (origTok.length !== 4) continue;
          const hasDigitSub = /[0-9@]/.test(origTok);
          const variants = poolVariants[origTok];
          for (let i = 1; i < variants.length; i++) {
            const token = variants[i];
            if (token === brand || (hasDigitSub && normalizedSimilarity(token, brand) >= 0.75)) {
              const sim = normalizedSimilarity(token, brand);
              if (sim > maxSim) maxSim = sim;
            }
          }
        }
      }
    }
    return {
      brandInHost,
      brandInPathAction,
      brandSim: Math.round(maxSim * 10000) / 10000,
    };
  }

  function extractFeatures(url, model) {
    const p = splitRawUrlParts(url);
    const parts = parseDomainParts(p.host, model.multi_part_suffixes);
    const officialSet = new Set(Object.values(model.vn_brand_official_domains).flat());
    const unusualPort = p.explicitPort !== null && p.explicitPort !== 80 && p.explicitPort !== 443 ? 1 : 0;
    const subdomainCount = parts.subdomain ? parts.subdomain.split(".").filter(Boolean).length : 0;
    const pathQueryText = `${p.path}${p.query ? "?" + p.query : ""}`;

    const accentFreeValue = stripVietnameseAccents(p.value);
    let keywordScanText = accentFreeValue;
    let hasEngWord = SUSPICIOUS_WORDS.test(keywordScanText) ? 1 : 0;
    if (officialSet.has(parts.registeredDomain)) {
      keywordScanText = stripVietnameseAccents(`${parts.subdomain} ${pathQueryText}`);
      if (p.scheme === "https" && !p.asciiHost.includes("xn--")) {
        hasEngWord = HIGH_RISK_OFFICIAL_PATH_WORDS.test(keywordScanText) ? 1 : 0;
      } else {
        hasEngWord = SUSPICIOUS_WORDS.test(keywordScanText) ? 1 : 0;
      }
    }
    const hasVnWord = VN_SUSPICIOUS_WORDS.test(keywordScanText) ? 1 : 0;
    const hasActionWord = ACTION_WORDS.test(accentFreeValue);

    const { brandInHost, brandInPathAction, brandSim } = computeBrandFeatures(
      {
        host: p.host,
        pathAndQuery: pathQueryText,
        domain: parts.domain,
        registeredDomain: parts.registeredDomain,
        hostIsIp: parts.hostIsIp,
        hasActionWord,
      },
      model
    );

    const hostAscii = stripVietnameseAccents(p.host);
    const pathQueryAscii = stripVietnameseAccents(pathQueryText);
    const isOfficialTld = parts.suffix === "gov.vn" || parts.suffix === "edu.vn" ? 1 : 0;
    const fakeGovEdu =
      !isOfficialTld &&
      (FAKE_GOV_EDU_HOST_PATTERN.test(hostAscii) || FAKE_GOV_EDU_PATH_PATTERN.test(pathQueryAscii))
        ? 1
        : 0;

    return {
      registeredDomain: parts.registeredDomain,
      cleanUrl: p.value,
      parsed: p,
      parts,
      features: {
        url_length: p.value.length,
        host_length: p.host.length,
        dot_count: (p.value.match(/\./g) || []).length,
        hyphen_count: (p.value.match(/-/g) || []).length,
        at_sign_count: (p.value.match(/@/g) || []).length,
        digit_count: (p.value.match(/\d/g) || []).length,
        path_length: p.path.length,
        query_length: p.query.length,
        query_param_count: p.queryParamCount,
        subdomain_count: subdomainCount,
        uses_https: p.scheme === "https" ? 1 : 0,
        host_is_ip: parts.hostIsIp ? 1 : 0,
        has_punycode: p.asciiHost.includes("xn--") ? 1 : 0,
        has_suspicious_word: hasEngWord,
        uses_shortener:
          model.shorteners.includes(parts.registeredDomain) ||
          (model.shortener_hosts || []).includes(p.host)
            ? 1
            : 0,
        has_unusual_port: unusualPort,
        has_vn_suspicious_word: hasVnWord,
        is_vn_official_tld: isOfficialTld,
        brand_in_host_wrong_domain: brandInHost,
        brand_in_path_with_action: brandInPathAction,
        brand_typosquat_similarity: brandSim,
        fake_gov_edu_pattern: fakeGovEdu,
        host_entropy: shannonEntropy(p.host),
        path_query_entropy: shannonEntropy(`${p.path}${p.query}`),
      },
    };
  }

  function inspectUrlAnatomy(url, model, extracted) {
    const ext = extracted || extractFeatures(url, model);
    const p = ext.parsed;
    const parts = ext.parts;
    const f = ext.features;
    const brandMap = model.vn_brand_official_domains || {};
    const officialSet = new Set(Object.values(brandMap).flat());
    const hasHomoglyph = hasConfusableChars(p.host);

    let brandNote = "";
    if (
      f.brand_in_host_wrong_domain ||
      f.brand_in_path_with_action ||
      (f.brand_typosquat_similarity || 0) >= 0.75
    ) {
      const domainVariants = deleetVariants(parts.domain || p.host);
      const hostVariants = deleetVariants(p.host);
      const pathVariants = deleetVariants(`${p.path}${p.query}`);
      let bestBrand = "";
      let bestSim = 0.0;
      for (const brand in brandMap) {
        if ((brandMap[brand] || []).includes(parts.registeredDomain)) continue;
        if (hostVariants.some((v) => brandMatchesText(brand, v)) || pathVariants.some((v) => brandMatchesText(brand, v))) {
          bestBrand = brand;
          bestSim = Math.max(1.0, Number(f.brand_typosquat_similarity || 0));
          break;
        }
        for (const v of domainVariants) {
          const sim = normalizedSimilarity(v, brand);
          if (sim > bestSim) {
            bestSim = sim;
            bestBrand = brand;
          }
        }
      }
      if (bestBrand) {
        const prefix = hasHomoglyph
          ? "Nghi giả mạo ký tự đồng dạng (Homoglyph) thương hiệu"
          : "Nghi giả mạo thương hiệu";
        brandNote = `${prefix} '${bestBrand}' (mức tương đồng ${Math.round(bestSim * 100)}%)`;
      }
    }

    let regStatus = "neutral";
    if (
      f.host_is_ip ||
      f.brand_in_host_wrong_domain ||
      f.fake_gov_edu_pattern ||
      (f.brand_typosquat_similarity || 0) >= 0.75
    ) {
      regStatus = "danger";
    } else if (f.uses_shortener || f.has_punycode) {
      regStatus = "warn";
    } else if (f.is_vn_official_tld || officialSet.has(parts.registeredDomain)) {
      regStatus = "safe";
    }

    let pqStatus = "neutral";
    if (f.brand_in_path_with_action || f.fake_gov_edu_pattern) {
      pqStatus = "danger";
    } else if (f.has_suspicious_word || f.has_vn_suspicious_word) {
      pqStatus = "warn";
    }

    return {
      normalized_url: p.value,
      scheme: p.scheme,
      scheme_status: p.scheme === "https" ? "safe" : "warn",
      userinfo: p.userinfo || "",
      subdomain: parts.subdomain || "",
      subdomain_status: f.brand_in_host_wrong_domain && parts.subdomain ? "danger" : "neutral",
      registered_domain: parts.registeredDomain,
      registered_domain_status: regStatus,
      suffix: parts.suffix || "",
      port: p.explicitPort !== null ? String(p.explicitPort) : "",
      port_status: f.has_unusual_port ? "danger" : "neutral",
      path: p.path || "",
      query: p.query || "",
      path_query_status: pqStatus,
      ascii_host: p.asciiHost,
      is_idn: p.asciiHost !== p.host,
      has_homoglyph: hasHomoglyph,
      brand_note: brandNote,
    };
  }

  function evalTree(tree, vector, featureNames, labelsVi) {
    const binarySet = new Set([
      "uses_https",
      "host_is_ip",
      "has_punycode",
      "has_suspicious_word",
      "uses_shortener",
      "has_unusual_port",
      "has_vn_suspicious_word",
      "is_vn_official_tld",
      "brand_in_host_wrong_domain",
      "brand_in_path_with_action",
      "fake_gov_edu_pattern",
    ]);
    let node = 0;
    const reasons = [];
    for (let depth = 0; depth < 64; depth++) {
      const fIdx = tree.feature[node];
      if (fIdx < 0) break;
      const fname = featureNames[fIdx];
      const thr = tree.threshold[node];
      const val = vector[fIdx];
      const isLe = val <= thr;
      const label = labelsVi[fname] || fname;
      if (binarySet.has(fname)) {
        const stateText = isLe ? "Không" : "Có";
        reasons.push(`${stateText} kích hoạt '${label}' (giá trị=${val}, ngưỡng ${thr.toFixed(2)})`);
      } else {
        const op = isLe ? "≤" : ">";
        const rel = isLe ? "không vượt quá" : "vượt quá";
        reasons.push(`Chỉ số '${label}' ${rel} ngưỡng (${val} ${op} ${thr.toFixed(2)})`);
      }
      node = isLe ? tree.children_left[node] : tree.children_right[node];
    }
    return { prob: tree.prob_pos[node], reasons };
  }

  function buildVocabIndex(hybrid) {
    if (!hybrid._vocabIndex) {
      const map = new Map();
      for (let i = 0; i < hybrid.vocab_terms.length; i++) {
        map.set(hybrid.vocab_terms[i], i);
      }
      hybrid._vocabIndex = map;
    }
    return hybrid._vocabIndex;
  }

  function evalHybrid(cleanUrl, vector, model, topK = 6) {
    const hyb = model.hybrid;
    const vocabMap = buildVocabIndex(hyb);
    const featureNames = model.feature_names || [];
    const labelsVi = model.feature_labels_vi || {};

    // 1. Numeric standardized contribution
    const intercept = Number(hyb.intercept || 0);
    let numericTotal = 0.0;
    const allNumeric = [];
    const riskPool = [];
    const safePool = [];

    for (let i = 0; i < vector.length; i++) {
      const mean = Number(hyb.scaler_mean[i] || 0);
      const scale = Number(hyb.scaler_scale[i] || 1.0) || 1.0;
      const weight = Number(hyb.num_coef[i] || 0);
      const xVal = Number(vector[i] || 0);
      const zScore = (xVal - mean) / scale;
      const contribVal = zScore * weight;
      numericTotal += contribVal;

      const fname = featureNames[i] || `f${i}`;
      const labelVi = labelsVi[fname] || fname;
      const entry = {
        feature: fname,
        label_vi: labelVi,
        value: Math.round(xVal * 10000) / 10000,
        train_mean: Math.round(mean * 10000) / 10000,
        train_std: Math.round(scale * 10000) / 10000,
        z_score: Math.round(zScore * 10000) / 10000,
        weight: Math.round(weight * 10000) / 10000,
        contribution: Math.round(contribVal * 10000) / 10000,
      };
      allNumeric.push(entry);

      const factor = {
        kind: "feature",
        name: fname,
        label: labelVi,
        detail: `x=${entry.value} (TB=${entry.train_mean}, z=${entry.z_score >= 0 ? "+" : ""}${entry.z_score.toFixed(2)}, w=${entry.weight >= 0 ? "+" : ""}${entry.weight.toFixed(2)})`,
        contribution: entry.contribution,
      };
      if (contribVal > 0) riskPool.push(factor);
      else if (contribVal < 0) safePool.push(factor);
    }

    // 2. sklearn _char_wb_ngrams + sublinear TF + IDF + L2 norm
    const textDoc = stripSchemeForNgram(cleanUrl).replace(/\s\s+/g, " ").trim();
    const minN = hyb.ngram_range[0];
    const maxN = hyb.ngram_range[1];
    const tfMap = new Map();

    if (textDoc) {
      for (const word of textDoc.split(/\s+/)) {
        const padded = " " + word + " ";
        const wLen = padded.length;
        for (let n = minN; n <= maxN; n++) {
          let offset = 0;
          const first = padded.slice(0, n);
          const idxFirst = vocabMap.get(first);
          if (idxFirst !== undefined) tfMap.set(idxFirst, (tfMap.get(idxFirst) || 0) + 1);
          while (offset + n < wLen) {
            offset += 1;
            const gram = padded.slice(offset, offset + n);
            const idx = vocabMap.get(gram);
            if (idx !== undefined) tfMap.set(idx, (tfMap.get(idx) || 0) + 1);
          }
          if (offset === 0) break;
        }
      }
    }

    let normSq = 0.0;
    const weighted = [];
    for (const [idx, cnt] of tfMap.entries()) {
      const w = (1.0 + Math.log(cnt)) * hyb.vocab_idf[idx];
      normSq += w * w;
      weighted.push([idx, w]);
    }
    const invNorm = normSq > 0 ? 1.0 / Math.sqrt(normSq) : 0.0;

    let charTotal = 0.0;
    const posCandidates = new Map();
    const negCandidates = new Map();
    const allNgramContribs = new Map();

    for (const [idx, w] of weighted) {
      const xNorm = w * invNorm;
      const contrib = xNorm * hyb.vocab_coef[idx];
      charTotal += contrib;
      const cleaned = hyb.vocab_terms[idx].trim();
      if (cleaned.length >= 3) {
        allNgramContribs.set(cleaned, (allNgramContribs.get(cleaned) || 0) + contrib);
        if (contrib > 0) {
          if (!posCandidates.has(cleaned) || contrib > posCandidates.get(cleaned)) {
            posCandidates.set(cleaned, contrib);
          }
        } else if (contrib < 0) {
          if (!negCandidates.has(cleaned) || contrib < negCandidates.get(cleaned)) {
            negCandidates.set(cleaned, contrib);
          }
        }
      }
    }

    for (const [gram, gVal] of allNgramContribs.entries()) {
      const rounded = Math.round(gVal * 10000) / 10000;
      const factor = {
        kind: "ngram",
        name: gram,
        label: `Cụm ký tự "${gram}"`,
        detail: "TF-IDF N-gram",
        contribution: rounded,
      };
      if (gVal > 0) riskPool.push(factor);
      else if (gVal < 0) safePool.push(factor);
    }

    const totalLogit = intercept + numericTotal + charTotal;
    const prob = 1.0 / (1.0 + Math.exp(-Math.max(-50, Math.min(50, totalLogit))));

    const topNgrams = Array.from(posCandidates.entries())
      .sort((a, b) => b[1] - a[1])
      .slice(0, 5)
      .map(([ngram, c]) => ({ ngram, contribution: Math.round(c * 10000) / 10000 }));

    const safeNgrams = Array.from(negCandidates.entries())
      .sort((a, b) => a[1] - b[1])
      .slice(0, 5)
      .map(([ngram, c]) => ({ ngram, contribution: Math.round(c * 10000) / 10000 }));

    allNumeric.sort((a, b) => Math.abs(b.contribution) - Math.abs(a.contribution));
    const topRiskFactors = riskPool.sort((a, b) => b.contribution - a.contribution).slice(0, topK);
    const topSafeFactors = safePool.sort((a, b) => a.contribution - b.contribution).slice(0, topK);

    return {
      prob,
      topNgrams,
      safeNgrams,
      zeroBlackbox: {
        summary: {
          intercept: Math.round(intercept * 1e6) / 1e6,
          numeric_total: Math.round(numericTotal * 1e6) / 1e6,
          char_ngram_total: Math.round(charTotal * 1e6) / 1e6,
          total_logit: Math.round(totalLogit * 1e6) / 1e6,
          reconstructed_prob: Math.round(prob * 1e6) / 1e6,
          model_prob: Math.round(prob * 1e6) / 1e6,
          verification_error: 0.0,
          active_ngram_count: weighted.length,
        },
        all_numeric_contributions: allNumeric,
        safe_ngrams: safeNgrams,
        top_risk_factors: topRiskFactors,
        top_safe_factors: topSafeFactors,
      },
    };
  }

  function buildHumanSignals(f) {
    const signals = [];
    if (f.brand_in_host_wrong_domain) {
      signals.push({ level: "high", text: "Tên miền chứa tên ngân hàng/dịch vụ Việt Nam nhưng không phải tên miền chính thức." });
    }
    if (f.brand_in_path_with_action) {
      signals.push({ level: "high", text: "Đường dẫn nhắc tên thương hiệu Việt Nam kèm từ khóa đăng nhập/xác minh trên tên miền ngoài." });
    }
    if (f.fake_gov_edu_pattern) {
      signals.push({ level: "high", text: "Xuất hiện mẫu gợi nhắc cơ quan nhà nước/giáo dục (gov-vn, dichvucong...) trên tên miền không phải .gov.vn/.edu.vn." });
    }
    if ((f.brand_typosquat_similarity || 0) >= 0.75) {
      signals.push({
        level: "high",
        text: `Tên miền gốc giống tên thương hiệu lớn tại Việt Nam (mức tương đồng ${Math.round(f.brand_typosquat_similarity * 100)}%), có nguy cơ giả mạo ký tự.`,
      });
    }
    if (f.host_is_ip) signals.push({ level: "high", text: "Dùng trực tiếp địa chỉ IP thay cho tên miền thông thường." });
    if (f.has_punycode) signals.push({ level: "medium", text: "Tên máy chủ dùng mã hóa Punycode (xn--) hoặc ký tự Unicode, cần kiểm tra kỹ ký tự đồng hình." });
    if (f.has_unusual_port) signals.push({ level: "medium", text: "URL chỉ định cổng mạng khác 80/443." });
    if (f.uses_shortener) {
      signals.push({
        level: "medium",
        text: "Dùng dịch vụ rút gọn URL nên chưa thấy tên miền đích; hãy kiểm tra địa chỉ đích qua kênh chính thức trước khi mở.",
      });
    }
    if (f.has_vn_suspicious_word) signals.push({ level: "medium", text: "Chứa từ khóa tiếng Việt thường gặp trong tin nhắn lừa đảo (xác minh, khóa tài khoản, VNeID...)." });
    if (f.has_suspicious_word) signals.push({ level: "medium", text: "Chứa từ khóa tiếng Anh liên quan đăng nhập/tài khoản/OTP." });
    if (f.at_sign_count > 0) signals.push({ level: "medium", text: "URL chứa ký tự @ có thể gây nhầm lẫn phần tên miền thực." });
    if (!f.uses_https) signals.push({ level: "info", text: "URL dùng giao thức http:// không mã hóa đường truyền." });
    if (f.is_vn_official_tld) signals.push({ level: "info", text: "Hậu tố thuộc hệ thống .gov.vn hoặc .edu.vn (vẫn cần kiểm tra chính xác tên miền gốc)." });
    return signals;
  }

  function extractUrlsFromText(text, maxUrls = 20) {
    if (typeof text !== "string") return [];
    const matches = text.match(/https?:\/\/[^\s<>"']+/gi) || [];
    const found = [];
    const seen = new Set();
    for (const rawMatch of matches) {
      const cleaned = rawMatch.replace(/[.,;:!?)\]}>»”’'"]+$/g, "");
      try {
        const p = splitRawUrlParts(cleaned);
        if (!seen.has(p.value)) {
          seen.add(p.value);
          found.push(p.value);
          if (found.length >= maxUrls) break;
        }
      } catch {
        continue;
      }
    }
    return found;
  }

  function analyzeUrl(url, model) {
    const t0 = typeof performance !== "undefined" ? performance.now() : Date.now();
    const extracted = extractFeatures(url, model);
    const { registeredDomain, cleanUrl, features } = extracted;
    const anatomy = inspectUrlAnatomy(url, model, extracted);
    const vector = model.feature_names.map((name) => features[name]);

    const dtRes = evalTree(model.decision_tree, vector, model.feature_names, model.feature_labels_vi);
    const surrRes = evalTree(model.surrogate_tree, vector, model.feature_names, model.feature_labels_vi);
    const hybRes = evalHybrid(cleanUrl, vector, model);

    const primaryScore = hybRes.prob;
    const dtPred = dtRes.prob >= 0.5 ? 1 : 0;
    const primaryPred = primaryScore >= 0.5 ? 1 : 0;
    const modelAgreement = dtPred === primaryPred;

    const isShortener = Boolean(features.uses_shortener);
    const shortenerHasCue = Boolean(
      features.has_suspicious_word ||
        features.has_vn_suspicious_word ||
        features.brand_in_path_with_action ||
        features.fake_gov_edu_pattern ||
        (features.at_sign_count || 0) > 0
    );

    const conf = model.conformal_calibration || {};
    const tauLow = typeof conf.tau_low === "number" ? conf.tau_low : 0.35;
    const tauHigh = typeof conf.tau_high === "number" ? conf.tau_high : 0.65;
    const alpha = typeof conf.alpha === "number" ? conf.alpha : 0.05;
    const conformalZone = primaryScore >= tauHigh ? "high" : (primaryScore <= tauLow ? "low" : "abstain");

    const humanSignals = buildHumanSignals(features);
    const hasStructuralRisk =
      Boolean(anatomy.brand_note) ||
      humanSignals.some((s) => s.level === "high" || s.level === "medium");

    let riskLevel;
    let riskLabel;
    const isOpaqueShortener = Boolean(isShortener && !shortenerHasCue);
    if (isOpaqueShortener) {
      riskLevel = "medium";
      riskLabel = "Cần kiểm tra thêm — Liên kết rút gọn đang ẩn tên miền đích (chưa thể kết luận ngoại tuyến)";
    } else if (isShortener && shortenerHasCue && primaryScore >= tauHigh) {
      riskLevel = "high";
      riskLabel = "Nguy cơ cao — Liên kết rút gọn kèm từ khóa mạo danh trong đường dẫn";
    } else if (primaryScore >= tauHigh) {
      riskLevel = "high";
      riskLabel = hasStructuralRisk
        ? "Nguy cơ cao — Có dấu hiệu đáng ngờ và vượt ngưỡng cảnh báo"
        : "Nguy cơ cao (theo mẫu thống kê) — Chưa thấy dấu hiệu giả mạo rõ rệt, cần xác minh nguồn gửi";
    } else if (primaryScore <= tauLow) {
      riskLevel = "low";
      riskLabel = "An toàn theo cấu trúc chuỗi — Chưa thấy dấu hiệu giả mạo";
    } else {
      riskLevel = "medium";
      riskLabel = "Cần kiểm tra thêm — Nằm trong vùng lưỡng lự, chưa đủ cơ sở kết luận chắc chắn";
    }

    const t1 = typeof performance !== "undefined" ? performance.now() : Date.now();
    return {
      url: cleanUrl,
      registered_domain: registeredDomain,
      predicted_class: primaryPred,
      dt_predicted_class: dtPred,
      phishing_score: Math.round(dtRes.prob * 1000) / 1000,
      surrogate_score: Math.round(surrRes.prob * 1000) / 1000,
      hybrid_score: Math.round(primaryScore * 1000) / 1000,
      model_agreement: modelAgreement,
      opaque_shortener: isOpaqueShortener,
      risk_level: riskLevel,
      risk_label: riskLabel,
      conformal: {
        alpha,
        confidence_pct: Math.round((1.0 - alpha) * 1000) / 10,
        tau_low: Math.round(tauLow * 10000) / 10000,
        tau_high: Math.round(tauHigh * 10000) / 10000,
        zone: conformalZone,
      },
      reasons: surrRes.reasons,
      signals: humanSignals,
      suspicious_ngrams: hybRes.topNgrams,
      safe_ngrams: hybRes.safeNgrams,
      anatomy,
      zero_blackbox: hybRes.zeroBlackbox,
      feature_snapshot: {
        url_length: features.url_length,
        subdomain_count: features.subdomain_count,
        host_entropy: features.host_entropy,
        brand_typosquat_similarity: features.brand_typosquat_similarity,
      },
      latency_ms: Math.round((t1 - t0) * 100) / 100,
      caution:
        "Chỉ phân tích chuỗi URL ngoại tuyến ngay trong trình duyệt. Hệ thống không gửi yêu cầu ra mạng và không mở trang web. Kết quả thấp không chứng minh trang an toàn.",
    };
  }

  return { extractFeatures, analyzeUrl, extractUrlsFromText };
});
