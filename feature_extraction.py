"""URL-only features. This module never makes network requests."""

import ipaddress
import re
from urllib.parse import parse_qsl, urlsplit


FEATURE_NAMES = [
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

SUSPICIOUS_WORDS = re.compile(
    r"(?:login|verify|update|secure|account|bank|password|signin|confirm|wallet|payment|otp)",
    re.IGNORECASE,
)
SHORTENERS = {
    "bit.ly",
    "tinyurl.com",
    "t.co",
    "is.gd",
    "ow.ly",
    "shorturl.at",
}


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


def extract_features(url: str) -> dict[str, float]:
    """Extract fixed, numeric URL-string features without contacting a host."""
    value = validate_url_text(url)
    parsed = urlsplit(value)
    host = (parsed.hostname or "").lower().rstrip(".")
    labels = [part for part in host.split(".") if part]
    try:
        ipaddress.ip_address(host)
        host_is_ip = 1
    except ValueError:
        host_is_ip = 0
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
        "subdomain_count": max(0, len(labels) - 2),
        "uses_https": int(parsed.scheme.lower() == "https"),
        "host_is_ip": host_is_ip,
        "has_punycode": int("xn--" in ascii_host),
        "has_suspicious_word": int(bool(SUSPICIOUS_WORDS.search(value))),
        "uses_shortener": int(host in SHORTENERS),
        "has_unusual_port": unusual_port,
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
    "subdomain_count": "số nhãn miền con",
    "uses_https": "URL dùng HTTPS",
    "host_is_ip": "hostname là địa chỉ IP",
    "has_punycode": "hostname có dạng punycode",
    "has_suspicious_word": "có từ khóa thường gặp trong URL lừa đảo",
    "uses_shortener": "dùng dịch vụ rút gọn URL",
    "has_unusual_port": "có cổng khác 80/443",
}
