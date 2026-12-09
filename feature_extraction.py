"""URL-only features with Vietnamese context support (v2.0). Never makes network requests."""

from collections import Counter
import ipaddress
import math
import re
import unicodedata
from urllib.parse import parse_qsl, urlsplit

try:
    import tldextract

    _TLD_EXTRACTOR = tldextract.TLDExtract(suffix_list_urls=(), cache_dir=False)
except ImportError:
    _TLD_EXTRACTOR = None


BASE_FEATURE_NAMES = [
    "url_length",
    "host_length",
    "dot_count",
    "hyphen_count",
    "at_sign_count",
    "digit_count",
    "path_length",
    "query_length",
    "query_param_count",
    "subdomain_count",
    "uses_https",
    "host_is_ip",
    "has_punycode",
    "has_suspicious_word",
    "uses_shortener",
    "has_unusual_port",
]

VN_FEATURE_NAMES = [
    "has_vn_suspicious_word",
    "is_vn_official_tld",
    "brand_in_host_wrong_domain",
    "brand_in_path_with_action",
    "brand_typosquat_similarity",
    "fake_gov_edu_pattern",
    "host_entropy",
    "path_query_entropy",
]

FEATURE_NAMES = BASE_FEATURE_NAMES + VN_FEATURE_NAMES

SUSPICIOUS_WORDS = re.compile(
    r"(?:login|verify|update|secure|account|bank|password|signin|confirm|wallet|payment|otp)",
    re.IGNORECASE,
)

HIGH_RISK_OFFICIAL_PATH_WORDS = re.compile(
    r"(?:verify|update|confirm|password|otp|wallet|payment)",
    re.IGNORECASE,
)

VN_SUSPICIOUS_WORDS = re.compile(
    r"(?:dangnhap|xacminh|baomat|dichvucong|vneid|thuethu|trungthuong|quatang|"
    r"vayvon|khoataikhoan|capnhat|nganhang|chuyentien|nhanthuong|mienphi|"
    r"hotro|congdan|baohiem|phatnguoi|hoso)",
    re.IGNORECASE,
)

ACTION_WORDS = re.compile(
    r"(?:login|verify|update|secure|account|password|signin|confirm|wallet|payment|otp|"
    r"dangnhap|xacminh|baomat|khoataikhoan|capnhat|chuyentien|nhanthuong|trungthuong|quatang|vayvon|phatnguoi)",
    re.IGNORECASE,
)

FAKE_GOV_EDU_HOST_PATTERN = re.compile(
    r"(?:gov[-_.]vn|edu[-_.]vn|dichvucong|congthongtin)",
    re.IGNORECASE,
)

FAKE_GOV_EDU_PATH_PATTERN = re.compile(
    r"(?:gov[-_.]vn|edu[-_.]vn)",
    re.IGNORECASE,
)

SHORTENERS = {
    "bit.ly",
    "tinyurl.com",
    "t.co",
    "is.gd",
    "ow.ly",
    "shorturl.at",
    "bom.so",
    "s.net.vn",
    "cutt.ly",
    "rb.gy",
    "rebrand.ly",
    "goo.gl",
    "v.gd",
    "tiny.cc",
    "by.com.vn",
    "rutgon.com.vn",
    "byvn.net",
    "rg.link",
    "forms.gle",
    "fb.me",
    "shp.ee",
    "bitly.com.vn",
    "t.ly",
    "short.gy",
    "lnkd.in",
    "youtu.be",
}

SHORTENER_HOSTS = {
    "s.shopee.vn",
    "shope.ee",
}

_MULTI_LEVEL_SUFFIXES = {
    "com.vn",
    "edu.vn",
    "gov.vn",
    "org.vn",
    "net.vn",
    "biz.vn",
    "ac.vn",
    "pro.vn",
    "info.vn",
    "health.vn",
    "int.vn",
    "name.vn",
    "id.vn",
    "io.vn",
    "ai.vn",
    "co.uk",
    "org.uk",
    "ac.uk",
    "gov.uk",
    "com.au",
    "edu.au",
    "gov.au",
    "co.jp",
    "ne.jp",
    "or.jp",
    "go.jp",
    "com.sg",
    "edu.sg",
    "gov.sg",
    "com.cn",
    "edu.cn",
    "gov.cn",
    "com.tw",
    "co.kr",
    "com.br",
    "com.my",
    "co.id",
    "co.th",
    "com.hk",
    "com.ph",
}

VN_BRAND_OFFICIAL_DOMAINS = {
    "vietcombank": {"vietcombank.com.vn"},
    "bidv": {"bidv.com.vn"},
    "agribank": {"agribank.com.vn"},
    "techcombank": {"techcombank.com", "techcombank.com.vn"},
    "vietinbank": {"vietinbank.vn"},
    "mbbank": {"mbbank.com.vn"},
    "acb": {"acb.com.vn"},
    "sacombank": {"sacombank.com.vn"},
    "vpbank": {"vpbank.com.vn"},
    "tpbank": {"tpbank.vn", "tpb.vn"},
    "hdbank": {"hdbank.com.vn"},
    "vib": {"vib.com.vn"},
    "shb": {"shb.com.vn"},
    "ocb": {"ocb.com.vn"},
    "msb": {"msb.com.vn"},
    "eximbank": {"eximbank.com.vn"},
    "seabank": {"seabank.com.vn"},
    "namabank": {"namabank.com.vn"},
    "momo": {"momo.vn"},
    "zalopay": {"zalopay.vn"},
    "vnpay": {"vnpay.vn"},
    "viettel": {"viettel.vn", "viettel.com.vn", "vietteltelecom.vn"},
    "vnpt": {"vnpt.vn", "vnpt.com.vn"},
    "mobifone": {"mobifone.vn"},
    "vnpost": {"vnpost.vn"},
    "vneid": {"vneid.gov.vn"},
    "dichvucong": {"dichvucong.gov.vn"},
    "chinhphu": {"chinhphu.vn"},
    "thuedientu": {"gdt.gov.vn"},
    "baohiemxahoi": {"baohiemxahoi.gov.vn"},
    "shopee": {"shopee.vn"},
    "lazada": {"lazada.vn"},
    "tiki": {"tiki.vn"},
    "evn": {"evn.com.vn"},
}

_ALL_OFFICIAL_DOMAINS = {
    dom for domains in VN_BRAND_OFFICIAL_DOMAINS.values() for dom in domains
}

_LEET_MAP_L = str.maketrans({"0": "o", "1": "l", "3": "e", "4": "a", "5": "s", "@": "a"})
_LEET_MAP_I = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "@": "a"})

_CONFUSABLE_CHARS_DICT = {
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "і": "i",
    "у": "y", "к": "k", "т": "t", "м": "m", "ѕ": "s", "ј": "j", "ν": "v",
    "ο": "o", "α": "a", "ε": "e", "ρ": "p", "А": "A", "Е": "E", "О": "O",
    "Р": "P", "С": "C", "Х": "X", "І": "I", "У": "Y", "К": "K", "Т": "T",
    "М": "M",
}
_CONFUSABLE_MAP = str.maketrans(_CONFUSABLE_CHARS_DICT)


def _has_confusable_chars(text: str) -> bool:
    return any(ch in _CONFUSABLE_CHARS_DICT for ch in (text or ""))


def _strip_vietnamese_accents(text: str) -> str:
    """Normalize Unicode Vietnamese & Cyrillic/Greek confusable text to ASCII lowercase."""
    replaced = (text or "").translate(_CONFUSABLE_MAP).replace("đ", "d").replace("Đ", "D")
    normalized = unicodedata.normalize("NFD", replaced)
    return "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")


def _deleet_variants(text: str) -> tuple[str, str, str]:
    base = _strip_vietnamese_accents(text).lower()
    return base, base.translate(_LEET_MAP_L), base.translate(_LEET_MAP_I)


def strip_scheme_for_ngram(url: str) -> str:
    """Strip http(s):// prefix and normalize lowercase for scheme-invariant Char N-gram modeling."""
    cleaned = (url or "").strip().lower()
    if cleaned.startswith("https://"):
        cleaned = cleaned[8:]
    elif cleaned.startswith("http://"):
        cleaned = cleaned[7:]
    return _strip_vietnamese_accents(cleaned)


def validate_url_text(url: str) -> str:
    """Return a normalized string or raise ValueError. No URL is opened."""
    if not isinstance(url, str):
        raise ValueError("Hãy nhập một URL dạng văn bản.")
    value = url.strip()
    if not value or len(value) > 2048:
        raise ValueError("URL phải có từ 1 đến 2048 ký tự.")
    if any(char.isspace() for char in value):
        raise ValueError("URL không được chứa khoảng trắng.")
    if not (value.lower().startswith("http://") or value.lower().startswith("https://")):
        raise ValueError("Chỉ chấp nhận URL bắt đầu bằng http:// hoặc https://.")
    try:
        parsed = urlsplit(value)
        host = parsed.hostname
        _ = parsed.port  # Forces invalid port text to raise ValueError.
    except ValueError as exc:
        raise ValueError("Cấu trúc URL hoặc cổng không hợp lệ.") from exc
    if not parsed.scheme or not host:
        raise ValueError("URL cần có hostname.")
    return value


def _is_ip_host(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def parse_domain_parts(host: str) -> dict[str, str | bool]:
    """Split hostname offline into subdomain, domain, suffix, and registered_domain."""
    clean_host = (host or "").lower().rstrip(".")
    if not clean_host:
        return {
            "subdomain": "",
            "domain": "",
            "suffix": "",
            "registered_domain": "",
            "host_is_ip": False,
        }
    if _is_ip_host(clean_host):
        return {
            "subdomain": "",
            "domain": "",
            "suffix": "",
            "registered_domain": clean_host,
            "host_is_ip": True,
        }

    if _TLD_EXTRACTOR is not None:
        ext = _TLD_EXTRACTOR(clean_host)
        suffix = ext.suffix.lower()
        domain = ext.domain.lower()
        subdomain = ext.subdomain.lower()
        registered = (
            f"{domain}.{suffix}" if domain and suffix else (domain or clean_host)
        )
        return {
            "subdomain": subdomain,
            "domain": domain,
            "suffix": suffix,
            "registered_domain": registered,
            "host_is_ip": False,
        }

    labels = [part for part in clean_host.split(".") if part]
    if len(labels) <= 1:
        return {
            "subdomain": "",
            "domain": clean_host,
            "suffix": "",
            "registered_domain": clean_host,
            "host_is_ip": False,
        }
    if len(labels) >= 3 and f"{labels[-2]}.{labels[-1]}" in _MULTI_LEVEL_SUFFIXES:
        suffix = f"{labels[-2]}.{labels[-1]}"
        domain = labels[-3]
        subdomain = ".".join(labels[:-3])
    else:
        suffix = labels[-1]
        domain = labels[-2]
        subdomain = ".".join(labels[:-2])
    return {
        "subdomain": subdomain,
        "domain": domain,
        "suffix": suffix,
        "registered_domain": f"{domain}.{suffix}" if domain and suffix else clean_host,
        "host_is_ip": False,
    }


def get_registered_domain(url: str) -> str:
    """Return offline eTLD+1 (or IP string) for grouping without data leakage."""
    value = validate_url_text(url)
    host = (urlsplit(value).hostname or "").lower().rstrip(".")
    return str(parse_domain_parts(host)["registered_domain"])


def _shannon_entropy(text: str) -> float:
    if not text:
        return 0.0
    counts = Counter(text)
    length = len(text)
    return round(
        -sum((count / length) * math.log2(count / length) for count in counts.values()),
        4,
    )


def _levenshtein_distance(a: str, b: str) -> int:
    if a == b:
        return 0
    if len(a) < len(b):
        a, b = b, a
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ch_a in enumerate(a, start=1):
        curr = [i]
        for j, ch_b in enumerate(b, start=1):
            cost = 0 if ch_a == ch_b else 1
            curr.append(min(curr[-1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def _normalized_similarity(a: str, b: str) -> float:
    max_len = max(len(a), len(b))
    if max_len == 0:
        return 0.0
    return 1.0 - (_levenshtein_distance(a, b) / max_len)


def _brand_matches_text(brand: str, text: str) -> bool:
    if len(brand) <= 4:
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(brand)}(?![a-z0-9])", text))
    return brand in text


def _contains_wrong_brand(variants: tuple[str, str, str], registered_domain: str) -> bool:
    for brand, official_set in VN_BRAND_OFFICIAL_DOMAINS.items():
        if any(_brand_matches_text(brand, v) for v in variants):
            if registered_domain not in official_set:
                return True
    return False


def _compute_brand_features(
    host: str,
    path_and_query: str,
    domain: str,
    registered_domain: str,
    host_is_ip: bool,
    has_action_word: bool,
) -> tuple[int, int, float]:
    host_variants = _deleet_variants(host)
    path_variants = _deleet_variants(path_and_query)

    brand_in_host = int(_contains_wrong_brand(host_variants, registered_domain))
    brand_in_path_action = int(
        has_action_word and _contains_wrong_brand(path_variants, registered_domain)
    )

    if host_is_ip or not domain or registered_domain in _ALL_OFFICIAL_DOMAINS:
        return brand_in_host, brand_in_path_action, 0.0

    raw_domain_ascii = _strip_vietnamese_accents(domain).lower()
    raw_tokens = [raw_domain_ascii] + [tok for tok in raw_domain_ascii.split("-") if len(tok) >= 4]
    pool_variants = {tok: _deleet_variants(tok) for tok in raw_tokens}

    max_sim = 0.0
    for brand in VN_BRAND_OFFICIAL_DOMAINS:
        if len(brand) >= 5:
            for variants in pool_variants.values():
                for token in variants:
                    if abs(len(token) - len(brand)) > max(3, len(brand) // 2):
                        continue
                    sim = _normalized_similarity(token, brand)
                    if sim > max_sim:
                        max_sim = sim
        elif len(brand) == 4:
            for orig_tok, variants in pool_variants.items():
                if len(orig_tok) != 4:
                    continue
                has_digit_sub = any(ch.isdigit() or ch == "@" for ch in orig_tok)
                for token in variants[1:]:
                    if token == brand or (has_digit_sub and _normalized_similarity(token, brand) >= 0.75):
                        sim = _normalized_similarity(token, brand)
                        if sim > max_sim:
                            max_sim = sim

    return brand_in_host, brand_in_path_action, round(max_sim, 4)


def defang_url(url: str) -> str:
    """Render URL non-clickable for safe display in CSV/reports."""
    text = (url or "").strip()
    if text.lower().startswith("https://"):
        text = "hxxps://" + text[8:]
    elif text.lower().startswith("http://"):
        text = "hxxp://" + text[7:]
    parts = text.split("/", 3)
    if len(parts) >= 3:
        parts[2] = parts[2].replace(".", "[.]")
        return "/".join(parts)
    return text.replace(".", "[.]")


def extract_features(url: str) -> dict[str, float]:
    """Extract 24 numeric URL-string features without contacting any host."""
    value = validate_url_text(url)
    parsed = urlsplit(value)
    host = (parsed.hostname or "").lower().rstrip(".")
    parts = parse_domain_parts(host)
    host_is_ip = int(bool(parts["host_is_ip"]))
    subdomain = str(parts["subdomain"])
    domain = str(parts["domain"])
    suffix = str(parts["suffix"])
    registered_domain = str(parts["registered_domain"])

    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("Cổng trong URL không hợp lệ.") from exc
    unusual_port = int(port is not None and port not in (80, 443))

    try:
        ascii_host = host.encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise ValueError("Hostname có ký tự không hợp lệ.") from exc

    query_params = parse_qsl(parsed.query, keep_blank_values=True)
    subdomain_count = len([p for p in subdomain.split(".") if p]) if subdomain else 0
    path_query_text = f"{parsed.path}{'?' + parsed.query if parsed.query else ''}"

    accent_free_value = _strip_vietnamese_accents(value)
    if registered_domain in _ALL_OFFICIAL_DOMAINS:
        keyword_scan_text = _strip_vietnamese_accents(f"{subdomain} {path_query_text}")
        if parsed.scheme.lower() == "https" and "xn--" not in ascii_host:
            has_eng_word = int(bool(HIGH_RISK_OFFICIAL_PATH_WORDS.search(keyword_scan_text)))
        else:
            has_eng_word = int(bool(SUSPICIOUS_WORDS.search(keyword_scan_text)))
    else:
        keyword_scan_text = accent_free_value
        has_eng_word = int(bool(SUSPICIOUS_WORDS.search(keyword_scan_text)))
    has_vn_word = int(bool(VN_SUSPICIOUS_WORDS.search(keyword_scan_text)))
    has_action_word = bool(ACTION_WORDS.search(accent_free_value))

    brand_in_host, brand_in_path_action, brand_sim = _compute_brand_features(
        host=host,
        path_and_query=path_query_text,
        domain=domain,
        registered_domain=registered_domain,
        host_is_ip=bool(host_is_ip),
        has_action_word=has_action_word,
    )

    host_ascii = _strip_vietnamese_accents(host)
    path_query_ascii = _strip_vietnamese_accents(path_query_text)
    fake_gov_edu = int(
        suffix not in {"gov.vn", "edu.vn"}
        and (
            bool(FAKE_GOV_EDU_HOST_PATTERN.search(host_ascii))
            or bool(FAKE_GOV_EDU_PATH_PATTERN.search(path_query_ascii))
        )
    )

    return {
        "url_length": len(value),
        "host_length": len(host),
        "dot_count": value.count("."),
        "hyphen_count": value.count("-"),
        "at_sign_count": value.count("@"),
        "digit_count": sum(char.isdigit() for char in value),
        "path_length": len(parsed.path),
        "query_length": len(parsed.query),
        "query_param_count": len(query_params),
        "subdomain_count": subdomain_count,
        "uses_https": int(parsed.scheme.lower() == "https"),
        "host_is_ip": host_is_ip,
        "has_punycode": int("xn--" in ascii_host),
        "has_suspicious_word": has_eng_word,
        "uses_shortener": int(registered_domain in SHORTENERS or host in SHORTENER_HOSTS),
        "has_unusual_port": unusual_port,
        "has_vn_suspicious_word": has_vn_word,
        "is_vn_official_tld": int(suffix in {"gov.vn", "edu.vn"}),
        "brand_in_host_wrong_domain": brand_in_host,
        "brand_in_path_with_action": brand_in_path_action,
        "brand_typosquat_similarity": brand_sim,
        "fake_gov_edu_pattern": fake_gov_edu,
        "host_entropy": _shannon_entropy(host),
        "path_query_entropy": _shannon_entropy(f"{parsed.path}{parsed.query}"),
    }


FEATURE_LABELS_VI = {
    "url_length": "độ dài URL",
    "host_length": "độ dài hostname",
    "dot_count": "số dấu chấm",
    "hyphen_count": "số dấu gạch nối",
    "at_sign_count": "số ký tự @",
    "digit_count": "số chữ số",
    "path_length": "độ dài đường dẫn",
    "query_length": "độ dài phần truy vấn",
    "query_param_count": "số tham số truy vấn",
    "subdomain_count": "số nhãn miền con (theo Public Suffix)",
    "uses_https": "URL dùng HTTPS",
    "host_is_ip": "hostname là địa chỉ IP",
    "has_punycode": "hostname có dạng punycode",
    "has_suspicious_word": "có từ khóa nhạy cảm tiếng Anh (login/otp/bank...)",
    "uses_shortener": "dùng dịch vụ rút gọn URL",
    "has_unusual_port": "có cổng khác 80/443",
    "has_vn_suspicious_word": "có từ khóa lừa đảo tiếng Việt không dấu/có dấu",
    "is_vn_official_tld": "thuộc tên miền chính thức .gov.vn / .edu.vn",
    "brand_in_host_wrong_domain": "tên thương hiệu/cơ quan VN nằm trong hostname ngoài tên miền chính thức",
    "brand_in_path_with_action": "tên thương hiệu VN trong đường dẫn kèm từ khóa đăng nhập/xác minh",
    "brand_typosquat_similarity": "độ giống ký tự giả mạo thương hiệu VN (typosquatting)",
    "fake_gov_edu_pattern": "chứa mẫu giả mạo gov.vn / edu.vn / dichvucong trên tên miền lạ",
    "host_entropy": "độ ngẫu nhiên (entropy) của hostname",
    "path_query_entropy": "độ ngẫu nhiên (entropy) của đường dẫn và truy vấn",
}


def build_human_signals(features: dict[str, float]) -> list[dict[str, str]]:
    """Build user-friendly structural signals for UI and error analysis."""
    signals: list[dict[str, str]] = []
    if features.get("brand_in_host_wrong_domain"):
        signals.append({
            "level": "high",
            "text": "Tên miền chứa tên ngân hàng/dịch vụ Việt Nam nhưng không phải tên miền chính thức.",
        })
    if features.get("brand_in_path_with_action"):
        signals.append({
            "level": "high",
            "text": "Đường dẫn nhắc tên thương hiệu Việt Nam kèm từ khóa đăng nhập/xác minh trên tên miền ngoài.",
        })
    if features.get("fake_gov_edu_pattern"):
        signals.append({
            "level": "high",
            "text": "Xuất hiện mẫu gợi nhắc cơ quan nhà nước/giáo dục (gov-vn, dichvucong...) trên tên miền không phải .gov.vn/.edu.vn.",
        })
    if features.get("brand_typosquat_similarity", 0) >= 0.75:
        signals.append({
            "level": "high",
            "text": f"Tên miền gốc giống tên thương hiệu lớn tại Việt Nam (mức tương đồng {features['brand_typosquat_similarity']:.0%}), có nguy cơ giả mạo ký tự.",
        })
    if features.get("host_is_ip"):
        signals.append({
            "level": "high",
            "text": "Dùng trực tiếp địa chỉ IP thay cho tên miền thông thường.",
        })
    if features.get("has_punycode"):
        signals.append({
            "level": "medium",
            "text": "Hostname dùng mã hóa punycode (xn--) hoặc ký tự Unicode, cần kiểm tra kỹ ký tự đồng dạng.",
        })
    if features.get("has_unusual_port"):
        signals.append({
            "level": "medium",
            "text": "URL chỉ định cổng mạng khác 80/443.",
        })
    if features.get("uses_shortener"):
        signals.append({
            "level": "medium",
            "text": (
                "Dùng dịch vụ rút gọn URL nên hệ thống ngoại tuyến chưa thấy tên miền đích thực tế. "
                "Gợi ý: thêm dấu '+' sau link bit.ly/...+ hoặc xem trước đích bằng unshorten.it / "
                "checkshorturl.com rồi dán URL đích thật vào SafeLink VN."
            ),
        })
    if features.get("has_vn_suspicious_word"):
        signals.append({
            "level": "medium",
            "text": "Chứa từ khóa tiếng Việt thường gặp trong tin nhắn lừa đảo (xác minh, khóa tài khoản, VNeID...).",
        })
    if features.get("has_suspicious_word"):
        signals.append({
            "level": "medium",
            "text": "Chứa từ khóa tiếng Anh liên quan đăng nhập/tài khoản/OTP.",
        })
    if features.get("at_sign_count", 0) > 0:
        signals.append({
            "level": "medium",
            "text": "URL chứa ký tự @ có thể gây nhầm lẫn phần tên miền thực.",
        })
    if not features.get("uses_https"):
        signals.append({
            "level": "info",
            "text": "URL dùng giao thức http:// không mã hóa đường truyền.",
        })
    if features.get("is_vn_official_tld"):
        signals.append({
            "level": "info",
            "text": "Hậu tố thuộc hệ thống .gov.vn hoặc .edu.vn (vẫn cần kiểm tra chính xác tên miền gốc).",
        })
    return signals


_URL_EXTRACT_PATTERN = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
_TRAILING_PUNCT = ".,;:!?)]}>»”’'\""


def inspect_url_anatomy(url: str) -> dict[str, object]:
    """Break a URL into visually color-coded structural segments offline."""
    value = validate_url_text(url)
    parsed = urlsplit(value)
    host = (parsed.hostname or "").lower().rstrip(".")
    parts = parse_domain_parts(host)
    features = extract_features(value)
    subdomain = str(parts["subdomain"])
    registered_domain = str(parts["registered_domain"])
    suffix = str(parts["suffix"])
    port = parsed.port
    ascii_host = host.encode("idna").decode("ascii").lower()
    userinfo = parsed.netloc.rsplit("@", 1)[0] if "@" in parsed.netloc else ""

    brand_note = ""
    if (
        features["brand_in_host_wrong_domain"]
        or features["brand_in_path_with_action"]
        or features["brand_typosquat_similarity"] >= 0.75
    ):
        domain_variants = _deleet_variants(str(parts["domain"]) or host)
        host_variants = _deleet_variants(host)
        path_variants = _deleet_variants(f"{parsed.path}{parsed.query}")
        best_brand = ""
        best_sim = 0.0
        for brand, official_set in VN_BRAND_OFFICIAL_DOMAINS.items():
            if registered_domain in official_set:
                continue
            if any(_brand_matches_text(brand, v) for v in host_variants + path_variants):
                best_brand = brand
                best_sim = max(1.0, float(features["brand_typosquat_similarity"]))
                break
            for v in domain_variants:
                sim = _normalized_similarity(v, brand)
                if sim > best_sim:
                    best_sim = sim
                    best_brand = brand
        has_homoglyph = _has_confusable_chars(host)
        if best_brand:
            prefix = "Nghi giả mạo ký tự đồng dạng (Homoglyph) thương hiệu" if has_homoglyph else "Nghi giả mạo thương hiệu"
            brand_note = (
                f"{prefix} '{best_brand}' "
                f"(mức tương đồng {round(best_sim * 100)}%)"
            )
    else:
        has_homoglyph = _has_confusable_chars(host)

    if features["host_is_ip"] or features["brand_in_host_wrong_domain"] or features["fake_gov_edu_pattern"] or features["brand_typosquat_similarity"] >= 0.75:
        reg_status = "danger"
    elif features["uses_shortener"] or features["has_punycode"]:
        reg_status = "warn"
    elif features["is_vn_official_tld"] or registered_domain in _ALL_OFFICIAL_DOMAINS:
        reg_status = "safe"
    else:
        reg_status = "neutral"

    if features["brand_in_path_with_action"] or features["fake_gov_edu_pattern"]:
        pq_status = "danger"
    elif features["has_suspicious_word"] or features["has_vn_suspicious_word"]:
        pq_status = "warn"
    else:
        pq_status = "neutral"

    return {
        "normalized_url": value,
        "scheme": parsed.scheme.lower(),
        "scheme_status": "safe" if parsed.scheme.lower() == "https" else "warn",
        "userinfo": userinfo,
        "subdomain": subdomain,
        "subdomain_status": "danger" if features["brand_in_host_wrong_domain"] and subdomain else "neutral",
        "registered_domain": registered_domain,
        "registered_domain_status": reg_status,
        "suffix": suffix,
        "port": str(port) if port is not None else "",
        "port_status": "danger" if features["has_unusual_port"] else "neutral",
        "path": parsed.path or "",
        "query": parsed.query or "",
        "path_query_status": pq_status,
        "ascii_host": ascii_host,
        "is_idn": ascii_host != host,
        "has_homoglyph": has_homoglyph,
        "brand_note": brand_note,
    }


def extract_urls_from_text(text: str, max_urls: int = 20) -> list[str]:
    """Extract unique http(s) URLs from raw SMS/Zalo/email text without network calls."""
    if not isinstance(text, str):
        return []
    found: list[str] = []
    seen: set[str] = set()
    for match in _URL_EXTRACT_PATTERN.findall(text):
        cleaned = match.rstrip(_TRAILING_PUNCT)
        try:
            norm = validate_url_text(cleaned)
        except ValueError:
            continue
        if norm not in seen:
            seen.add(norm)
            found.append(norm)
            if len(found) >= max_urls:
                break
    return found
