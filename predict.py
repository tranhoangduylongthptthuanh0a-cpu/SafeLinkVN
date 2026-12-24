"""Standalone offline CLI for SafeLink VN v2.0 model inference (no Flask, no network calls)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import time

import joblib

from feature_extraction import (
    FEATURE_LABELS_VI,
    FEATURE_NAMES,
    build_human_signals,
    extract_features,
    inspect_url_anatomy,
)
import models as _custom_models  # noqa: F401  # Registers custom classes for joblib.load


ROOT = Path(__file__).resolve().parent
DEFAULT_MODEL_PATH = ROOT / "model.joblib"


def _humanize_branch(feature_name: str, value: float, is_le: bool, threshold: float) -> str:
    label = FEATURE_LABELS_VI.get(feature_name, feature_name)
    binary_features = {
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
    }
    if feature_name in binary_features:
        state_text = "Không" if is_le else "Có"
        return f"{state_text} kích hoạt '{label}' (giá trị={value:g}, ngưỡng {threshold:.2f})"
    op = "≤" if is_le else ">"
    relation = "không vượt quá" if is_le else "vượt quá"
    return f"Chỉ số '{label}' {relation} ngưỡng ({value:g} {op} {threshold:.2f})"


def explain_tree_path_vi(model, feature_values: list[float], feature_names: list[str]) -> list[str]:
    """Trace decision path of a scikit-learn tree classifier in Vietnamese."""
    tree = model.tree_
    node = 0
    reasons: list[str] = []
    for _ in range(tree.max_depth + 1):
        feature_index = int(tree.feature[node])
        if feature_index < 0 or feature_index >= len(feature_names):
            break
        feature_name = feature_names[feature_index]
        threshold = float(tree.threshold[node])
        value = float(feature_values[feature_index])
        is_le = value <= threshold
        reasons.append(_humanize_branch(feature_name, value, is_le, threshold))
        node = int(tree.children_left[node] if is_le else tree.children_right[node])
    return reasons


def _predict_pos_prob(clf, X_input) -> float:
    probs = clf.predict_proba(X_input)[0]
    classes = list(clf.classes_)
    return float(probs[classes.index(1)]) if 1 in classes else 0.0


def load_bundle(model_path: Path = DEFAULT_MODEL_PATH) -> tuple[dict, float]:
    """Load standalone serialized model bundle and return (bundle, load_ms)."""
    if not model_path.exists():
        raise SystemExit(f"Không tìm thấy tệp mô hình: {model_path}")
    t0 = time.perf_counter()
    loaded = joblib.load(model_path)
    load_ms = round((time.perf_counter() - t0) * 1000, 2)
    if isinstance(loaded, dict) and "decision_tree" in loaded:
        return loaded, load_ms
    bundle = {
        "decision_tree": loaded,
        "surrogate_tree": loaded,
        "random_forest": None,
        "hybrid_model": None,
        "feature_names": FEATURE_NAMES[: getattr(loaded, "n_features_in_", len(FEATURE_NAMES))],
    }
    return bundle, load_ms


def predict_url(url: str, bundle: dict) -> dict:
    """Run standalone offline prediction and Zero-Blackbox explanation for one URL."""
    t0 = time.perf_counter()
    features = extract_features(url)
    anatomy = inspect_url_anatomy(url)
    reg_domain = str(anatomy["registered_domain"])
    model_features = bundle.get("feature_names") or FEATURE_NAMES
    vector = [features[name] for name in model_features]
    clean_url = url.strip()

    dt_model = bundle["decision_tree"]
    surrogate_model = bundle.get("surrogate_tree") or dt_model
    rf_model = bundle.get("random_forest")
    hybrid_model = bundle.get("hybrid_model")

    dt_score = _predict_pos_prob(dt_model, [vector])
    surrogate_score = _predict_pos_prob(surrogate_model, [vector])
    rf_score = _predict_pos_prob(rf_model, [vector]) if rf_model is not None else None
    if hybrid_model is not None:
        hybrid_probs = hybrid_model.predict_proba([clean_url], X_num=[vector])[0]
        h_classes = list(hybrid_model.classes_)
        hybrid_score = float(hybrid_probs[h_classes.index(1)]) if 1 in h_classes else 0.0
        ngrams = hybrid_model.explain_suspicious_ngrams(clean_url, top_k=5)
        zero_blackbox = hybrid_model.explain_zero_blackbox(clean_url, X_num=[vector], top_k=5)
    else:
        hybrid_score = None
        ngrams = []
        zero_blackbox = None

    primary_score = (
        hybrid_score
        if hybrid_score is not None
        else (rf_score if rf_score is not None else dt_score)
    )
    is_shortener = bool(features.get("uses_shortener"))
    shortener_has_cue = bool(
        features.get("has_suspicious_word")
        or features.get("has_vn_suspicious_word")
        or features.get("brand_in_path_with_action")
        or features.get("fake_gov_edu_pattern")
        or features.get("at_sign_count", 0) > 0
    )

    conf = bundle.get("conformal_calibration") or {}
    tau_low = float(conf.get("tau_low", 0.35))
    tau_high = float(conf.get("tau_high", 0.65))
    alpha = float(conf.get("alpha", 0.05))
    conformal_zone = (
        "high" if primary_score >= tau_high else ("low" if primary_score <= tau_low else "abstain")
    )

    human_signals = build_human_signals(features)
    has_structural_risk = bool(anatomy.get("brand_note")) or any(
        s.get("level") in ("high", "medium") for s in human_signals
    )

    is_opaque_shortener = bool(is_shortener and not shortener_has_cue)
    if is_opaque_shortener:
        risk_level = "medium"
        risk_label = "Cần kiểm tra thêm — Liên kết rút gọn đang ẩn tên miền đích (chưa thể kết luận ngoại tuyến)"
    elif is_shortener and shortener_has_cue and primary_score >= tau_high:
        risk_level = "high"
        risk_label = "Nguy cơ cao — Liên kết rút gọn kèm từ khóa mạo danh trong đường dẫn"
    elif primary_score >= tau_high:
        risk_level = "high"
        risk_label = (
            "Nguy cơ cao — Có dấu hiệu đáng ngờ và vượt ngưỡng cảnh báo"
            if has_structural_risk
            else "Nguy cơ cao (theo mẫu thống kê) — Chưa thấy dấu hiệu giả mạo rõ rệt, cần xác minh nguồn gửi"
        )
    elif primary_score <= tau_low:
        risk_level = "low"
        risk_label = "An toàn theo cấu trúc chuỗi — Chưa thấy dấu hiệu giả mạo"
    else:
        risk_level = "medium"
        risk_label = "Cần kiểm tra thêm — Nằm trong vùng lưỡng lự, chưa đủ cơ sở kết luận chắc chắn"

    latency_ms = round((time.perf_counter() - t0) * 1000, 2)
    return {
        "url": clean_url,
        "registered_domain": reg_domain,
        "opaque_shortener": is_opaque_shortener,
        "risk_level": risk_level,
        "risk_label": risk_label,
        "conformal": {
            "alpha": alpha,
            "confidence_pct": round((1.0 - alpha) * 100, 1),
            "tau_low": round(tau_low, 4),
            "tau_high": round(tau_high, 4),
            "zone": conformal_zone,
        },
        "hybrid_score": round(hybrid_score, 4) if hybrid_score is not None else None,
        "random_forest_score": round(rf_score, 4) if rf_score is not None else None,
        "decision_tree_score": round(dt_score, 4),
        "surrogate_score": round(surrogate_score, 4),
        "suspicious_ngrams": ngrams,
        "anatomy": anatomy,
        "zero_blackbox": zero_blackbox,
        "signals": human_signals,
        "reasons": explain_tree_path_vi(surrogate_model, vector, model_features),
        "latency_ms": latency_ms,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Chạy suy luận ngoại tuyến SafeLink VN v2.0 từ model.joblib.")
    parser.add_argument("urls", nargs="*", help="Danh sách URL cần kiểm tra.")
    parser.add_argument("--file", type=Path, help="Đọc thêm URL từ tệp văn bản (mỗi dòng 1 URL).")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL_PATH, help="Đường dẫn tới model.joblib.")
    parser.add_argument("--json", action="store_true", help="Xuất kết quả dạng JSON.")
    args = parser.parse_args()

    inputs = [u.strip() for u in args.urls if u.strip()]
    if args.file:
        if not args.file.exists():
            raise SystemExit(f"Không tìm thấy tệp URL: {args.file}")
        inputs.extend(line.strip() for line in args.file.read_text(encoding="utf-8").splitlines() if line.strip())

    if not inputs:
        parser.error("Hãy truyền ít nhất 1 URL hoặc dùng --file.")

    bundle, load_ms = load_bundle(args.model)
    results = []
    for url in inputs:
        try:
            results.append(predict_url(url, bundle))
        except ValueError as exc:
            results.append({"url": url, "error": str(exc), "risk_level": "error"})

    if args.json:
        print(json.dumps({"model_load_ms": load_ms, "results": results}, ensure_ascii=False, indent=2))
        return

    print(f"Đã nạp mô hình độc lập ({args.model.name}) trong {load_ms:.2f} ms")
    for item in results:
        if "error" in item:
            print(f"[ERROR] {item['url']} -> {item['error']}")
            continue
        print(
            f"[{item['risk_level'].upper():6s}] Hyb={item['hybrid_score']:.3f} | "
            f"RF={item['random_forest_score']:.3f} | DT={item['decision_tree_score']:.3f} | "
            f"Surr={item['surrogate_score']:.3f} | {item['latency_ms']:.2f} ms | "
            f"eTLD+1={item['registered_domain']} | {item['url']}"
        )
        if item.get("zero_blackbox"):
            s = item["zero_blackbox"]["summary"]
            print(
                f"   Zero-Blackbox: b={s['intercept']:+.3f} + num24={s['numeric_total']:+.3f} "
                f"+ ngram={s['char_ngram_total']:+.3f} = z={s['total_logit']:+.3f} -> "
                f"P={s['reconstructed_prob']:.4f} (err={s['verification_error']:.2e})"
            )
            r_top = ", ".join(f"{f['label']}({f['contribution']:+.2f})" for f in item["zero_blackbox"]["top_risk_factors"][:2])
            s_top = ", ".join(f"{f['label']}({f['contribution']:+.2f})" for f in item["zero_blackbox"]["top_safe_factors"][:2])
            if r_top:
                print(f"   (+) Kéo về phishing: {r_top}")
            if s_top:
                print(f"   (-) Kéo về an toàn : {s_top}")
        for reason in item["reasons"][:3]:
            print(f"   - {reason}")


if __name__ == "__main__":
    main()
