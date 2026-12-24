"""Local SafeLink VN v2.0 demo. Analyzes URL text only and never contacts any host."""

import json
import os
from pathlib import Path
import threading
import time

from flask import Flask, abort, jsonify, render_template, request, send_from_directory
import joblib

from feature_extraction import (
    FEATURE_LABELS_VI,
    FEATURE_NAMES,
    build_human_signals,
    extract_features,
    extract_urls_from_text,
    inspect_url_anatomy,
)
import models as _custom_models  # noqa: F401  # Ensures custom estimators resolve under joblib.load


ROOT = Path(__file__).resolve().parent
DEFAULT_MODEL_PATH = ROOT / "model.joblib"
DEFAULT_REPORT_PATH = ROOT / "reports" / "latest_evaluation.json"
FIGURE_ORDER = (
    "model_comparison.png",
    "roc_pr_curves.png",
    "ablation_vn_features.png",
    "confusion_matrix_comparison.png",
)
ALLOWED_FIGURES = set(FIGURE_ORDER)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 32 * 1024
app.config["MODEL_PATH"] = DEFAULT_MODEL_PATH
app.config["REPORT_PATH"] = DEFAULT_REPORT_PATH

_CACHE_LOCK = threading.Lock()
_MODEL_CACHE: dict[str, object] = {"path": None, "mtime": None, "bundle": None}


def _load_model_bundle() -> dict | None:
    model_path = Path(app.config["MODEL_PATH"])
    if not model_path.exists():
        return None
    mtime = model_path.stat().st_mtime
    with _CACHE_LOCK:
        if (
            _MODEL_CACHE["bundle"] is not None
            and _MODEL_CACHE["path"] == str(model_path)
            and _MODEL_CACHE["mtime"] == mtime
        ):
            return _MODEL_CACHE["bundle"]  # type: ignore[return-value]

        loaded = joblib.load(model_path)
        if isinstance(loaded, dict) and "decision_tree" in loaded:
            bundle = loaded
        else:
            bundle = {
                "decision_tree": loaded,
                "random_forest": None,
                "hybrid_model": None,
                "feature_names": FEATURE_NAMES[: getattr(loaded, "n_features_in_", len(FEATURE_NAMES))],
            }
        _MODEL_CACHE["path"] = str(model_path)
        _MODEL_CACHE["mtime"] = mtime
        _MODEL_CACHE["bundle"] = bundle
        return bundle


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
    """Describe the actual decision-tree path in readable Vietnamese plus thresholds."""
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
    probabilities = clf.predict_proba(X_input)[0]
    classes = list(clf.classes_)
    return float(probabilities[classes.index(1)]) if 1 in classes else 0.0


def analyze_single_url(url: str, bundle: dict) -> dict:
    """Analyze a single URL string offline with exact Zero-Blackbox attribution."""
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

    phishing_score = _predict_pos_prob(dt_model, [vector])
    surrogate_score = _predict_pos_prob(surrogate_model, [vector])
    ensemble_score = _predict_pos_prob(rf_model, [vector]) if rf_model is not None else None
    if hybrid_model is not None:
        hybrid_probs = hybrid_model.predict_proba([clean_url], X_num=[vector])[0]
        h_classes = list(hybrid_model.classes_)
        hybrid_score = float(hybrid_probs[h_classes.index(1)]) if 1 in h_classes else 0.0
        suspicious_ngrams = hybrid_model.explain_suspicious_ngrams(clean_url, top_k=5)
        zero_blackbox = hybrid_model.explain_zero_blackbox(clean_url, X_num=[vector], top_k=8)
        safe_ngrams = zero_blackbox["safe_ngrams"]
    else:
        hybrid_score = None
        suspicious_ngrams = []
        zero_blackbox = None
        safe_ngrams = []

    primary_score = (
        hybrid_score
        if hybrid_score is not None
        else (ensemble_score if ensemble_score is not None else phishing_score)
    )
    dt_pred = int(phishing_score >= 0.5)
    primary_pred = int(primary_score >= 0.5)
    model_agreement = dt_pred == primary_pred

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
        "predicted_class": primary_pred,
        "dt_predicted_class": dt_pred,
        "phishing_score": round(phishing_score, 3),
        "surrogate_score": round(surrogate_score, 3),
        "ensemble_score": round(ensemble_score, 3) if ensemble_score is not None else None,
        "hybrid_score": round(hybrid_score, 3) if hybrid_score is not None else None,
        "model_agreement": model_agreement,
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
        "reasons": explain_tree_path_vi(surrogate_model, vector, model_features),
        "signals": human_signals,
        "suspicious_ngrams": suspicious_ngrams,
        "safe_ngrams": safe_ngrams,
        "anatomy": anatomy,
        "zero_blackbox": zero_blackbox,
        "latency_ms": latency_ms,
        "feature_snapshot": {
            "url_length": int(features["url_length"]),
            "subdomain_count": int(features["subdomain_count"]),
            "host_entropy": features["host_entropy"],
            "brand_typosquat_similarity": features["brand_typosquat_similarity"],
        },
        "caution": (
            "Chỉ phân tích chuỗi URL ngoại tuyến. Hệ thống không truy cập trang web. "
            "Kết quả thấp không chứng minh trang an toàn; luôn kiểm tra tên miền qua kênh chính thức."
        ),
    }


@app.get("/")
def home():
    return render_template("index.html")


@app.post("/analyze")
def analyze():
    payload = request.get_json(silent=True) or {}
    url = payload.get("url", "")
    bundle = _load_model_bundle()
    if bundle is None:
        return (
            jsonify({
                "error": "Mô hình chưa được huấn luyện. Hãy chuẩn bị dữ liệu có nguồn và chạy train_model.py."
            }),
            503,
        )
    try:
        result = analyze_single_url(url, bundle)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(result)


@app.post("/analyze-batch")
def analyze_batch():
    payload = request.get_json(silent=True) or {}
    raw_urls = payload.get("urls")
    if not isinstance(raw_urls, list):
        return jsonify({"error": "Trường 'urls' phải là một danh sách."}), 400
    cleaned = [str(item).strip() for item in raw_urls if str(item).strip()]
    if not cleaned:
        return jsonify({"error": "Hãy nhập ít nhất một URL hợp lệ."}), 400
    if len(cleaned) > 20:
        return jsonify({"error": "Tối đa 20 URL cho mỗi lần phân tích hàng loạt."}), 400

    bundle = _load_model_bundle()
    if bundle is None:
        return (
            jsonify({
                "error": "Mô hình chưa được huấn luyện. Hãy chuẩn bị dữ liệu có nguồn và chạy train_model.py."
            }),
            503,
        )

    results = []
    counts = {"high": 0, "medium": 0, "low": 0, "error": 0}
    for url in cleaned:
        try:
            item = analyze_single_url(url, bundle)
            counts[item["risk_level"]] += 1
            results.append(item)
        except ValueError as exc:
            counts["error"] += 1
            results.append({"url": url, "error": str(exc), "risk_level": "error"})

    return jsonify({"results": results, "summary": counts})


@app.post("/analyze-message")
def analyze_message():
    payload = request.get_json(silent=True) or {}
    text = payload.get("text", "")
    if not isinstance(text, str) or not text.strip():
        return jsonify({"error": "Hãy dán nội dung tin nhắn hoặc văn bản có chứa URL."}), 400
    if len(text) > 8000:
        return jsonify({"error": "Nội dung tin nhắn tối đa 8000 ký tự."}), 400

    bundle = _load_model_bundle()
    if bundle is None:
        return (
            jsonify({
                "error": "Mô hình chưa được huấn luyện. Hãy chuẩn bị dữ liệu có nguồn và chạy train_model.py."
            }),
            503,
        )

    extracted = extract_urls_from_text(text, max_urls=20)
    if not extracted:
        return jsonify({
            "extracted_urls": [],
            "results": [],
            "summary": {"high": 0, "medium": 0, "low": 0, "error": 0},
            "message": "Không tìm thấy đường dẫn http:// hoặc https:// nào trong đoạn tin nhắn.",
        })

    results = []
    counts = {"high": 0, "medium": 0, "low": 0, "error": 0}
    for url in extracted:
        try:
            item = analyze_single_url(url, bundle)
            counts[item["risk_level"]] += 1
            results.append(item)
        except ValueError as exc:
            counts["error"] += 1
            results.append({"url": url, "error": str(exc), "risk_level": "error"})

    return jsonify({"extracted_urls": extracted, "results": results, "summary": counts})


@app.get("/evaluation-report")
def evaluation_report():
    report_path = Path(app.config["REPORT_PATH"])
    if not report_path.exists():
        return jsonify({"available": False, "available_figures": []})
    data = json.loads(report_path.read_text(encoding="utf-8"))
    figures_dir = report_path.parent / "figures"
    available_figures = [
        name for name in FIGURE_ORDER if (figures_dir / name).exists()
    ]
    return jsonify({
        "available": True,
        "report": data,
        "available_figures": available_figures,
    })


@app.get("/reports/figures/<filename>")
def evaluation_figure(filename: str):
    if filename not in ALLOWED_FIGURES:
        abort(404)
    figures_dir = Path(app.config["REPORT_PATH"]).parent / "figures"
    if not (figures_dir / filename).exists():
        abort(404)
    return send_from_directory(figures_dir, filename)


@app.get("/model-info")
def model_info():
    report_path = Path(app.config["REPORT_PATH"])
    bundle = _load_model_bundle()
    if not report_path.exists():
        return jsonify({
            "available": False,
            "model_loaded": bundle is not None,
            "message": "Chưa có tệp reports/latest_evaluation.json. Chạy train_model.py trên dữ liệu hợp lệ để cập nhật.",
        })
    data = json.loads(report_path.read_text(encoding="utf-8"))
    ds = data.get("dataset_summary", {})
    cv = data.get("cv_models", {})
    surr = data.get("surrogate_distillation", {})
    hyb = cv.get("hybrid_vn_char_lr", {})
    return jsonify({
        "available": True,
        "model_loaded": bundle is not None,
        "trained_at": data.get("trained_at"),
        "split": data.get("split"),
        "feature_count_total": data.get("feature_count_total"),
        "unique_urls": ds.get("unique_urls"),
        "unique_registered_domains": ds.get("unique_registered_domains"),
        "decision_tree_f1": cv.get("decision_tree", {}).get("f1_phishing"),
        "random_forest_f1": cv.get("random_forest", {}).get("f1_phishing"),
        "hybrid_f1": hyb.get("f1_phishing"),
        "hybrid_pr_auc": hyb.get("pr_auc"),
        "hybrid_recall_at_fpr_5pct": hyb.get("recall_at_fpr_5pct"),
        "surrogate_fidelity": surr.get("surrogate_fidelity_to_hybrid"),
    })


if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "5000"))
    app.run(host=host, port=port, debug=False)
