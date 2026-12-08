"""Local SafeLink VN demo. It analyzes URL text only and never visits it."""

from pathlib import Path
from urllib.parse import urlsplit

import joblib
from flask import Flask, jsonify, render_template, request

from feature_extraction import FEATURE_LABELS_VI, FEATURE_NAMES, extract_features


ROOT = Path(__file__).resolve().parent
MODEL_PATH = ROOT / "model.joblib"
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024


def explain_tree_path(model, feature_values):
    """Describe the actual decision-tree path in plain Vietnamese."""
    tree = model.tree_
    node = 0
    reasons = []
    for _ in range(tree.max_depth + 1):
        feature_index = tree.feature[node]
        if feature_index < 0:
            break
        feature_name = FEATURE_NAMES[feature_index]
        threshold = float(tree.threshold[node])
        value = float(feature_values[feature_index])
        operator = "≤" if value <= threshold else ">"
        label = FEATURE_LABELS_VI.get(feature_name, feature_name)
        reasons.append(f"{label}: {value:g} {operator} ngưỡng {threshold:.2f}")
        node = tree.children_left[node] if value <= threshold else tree.children_right[node]
    return reasons[:5]


def parse_url_parts(url):
    """Return text-only URL components without making any network requests."""
    cleaned = url.strip()
    parsed = urlsplit(cleaned)
    host = (parsed.hostname or "").lower().rstrip(".")
    port = parsed.port
    return {
        "normalized_url": cleaned,
        "scheme": parsed.scheme.lower(),
        "hostname": host,
        "port": str(port) if port is not None else f"Mặc định ({parsed.scheme.lower()})",
        "path": parsed.path or "/",
        "query": parsed.query or "(không có)",
    }


@app.get("/")
def home():
    return render_template("index.html", model_ready=MODEL_PATH.exists())


@app.post("/analyze")
def analyze():
    payload = request.get_json(silent=True) or {}
    url = payload.get("url", "")
    try:
        features = extract_features(url)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    signals = [
        FEATURE_LABELS_VI[name]
        for name in ("host_is_ip", "has_punycode", "has_suspicious_word", "uses_shortener", "has_unusual_port")
        if features[name]
    ]
    extracted_features = [
        {
            "name": name,
            "label": FEATURE_LABELS_VI[name],
            "value": features[name],
        }
        for name in FEATURE_NAMES
    ]
    parsed_parts = parse_url_parts(url)
    caution = (
        "Chỉ phân tích chuỗi URL. Không truy cập website. "
        "Kết quả thấp không chứng minh an toàn; hãy kiểm tra tên miền qua kênh chính thức."
    )

    if not MODEL_PATH.exists():
        return jsonify({
            "model_ready": False,
            "status_message": "Mô hình chưa sẵn sàng — chưa thể đưa ra dự đoán",
            "parsed_parts": parsed_parts,
            "features": extracted_features,
            "signals": signals,
            "caution": caution,
        })

    model = joblib.load(MODEL_PATH)
    vector = [features[name] for name in FEATURE_NAMES]
    probabilities = model.predict_proba([vector])[0]
    classes = list(model.classes_)
    phishing_score = float(probabilities[classes.index(1)]) if 1 in classes else 0.0
    predicted_class = int(model.predict([vector])[0])
    risk = (
        "Mô hình xếp URL vào nhóm phishing"
        if predicted_class == 1
        else "Mô hình xếp URL vào nhóm benign trong dữ liệu"
    )

    return jsonify({
        "model_ready": True,
        "risk": risk,
        "phishing_score": round(phishing_score, 3),
        "reasons": explain_tree_path(model, vector),
        "parsed_parts": parsed_parts,
        "features": extracted_features,
        "signals": signals,
        "caution": caution,
    })


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
