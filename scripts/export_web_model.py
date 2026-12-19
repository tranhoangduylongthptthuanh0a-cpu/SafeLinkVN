"""Export trained SafeLink VN v2.0 model weights and metadata to compact JSON for static web UI."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import sys

import joblib

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from feature_extraction import (
    FEATURE_LABELS_VI,
    FEATURE_NAMES,
    SHORTENER_HOSTS,
    SHORTENERS,
    VN_BRAND_OFFICIAL_DOMAINS,
    _MULTI_LEVEL_SUFFIXES,
)
import models as _custom_models  # noqa: F401


def _serialize_tree(clf) -> dict:
    tree = clf.tree_
    classes = [int(c) for c in clf.classes_]
    pos_idx = classes.index(1) if 1 in classes else 0
    prob_pos: list[float] = []
    for i in range(tree.node_count):
        counts = tree.value[i][0]
        total = float(counts.sum())
        p1 = float(counts[pos_idx] / total) if total > 0 else 0.0
        prob_pos.append(round(p1, 6))
    return {
        "children_left": [int(x) for x in tree.children_left],
        "children_right": [int(x) for x in tree.children_right],
        "feature": [int(x) for x in tree.feature],
        "threshold": [round(float(x), 6) for x in tree.threshold],
        "prob_pos": prob_pos,
    }


def _sanitize_report_for_web(report: dict) -> dict:
    """Strip host-specific absolute filesystem paths before writing static web artifacts."""
    cleaned = json.loads(json.dumps(report))
    if isinstance(cleaned.get("decision_tree_rules_file"), str):
        cleaned["decision_tree_rules_file"] = "reports/decision_tree_rules.txt"
    err = cleaned.get("error_analysis")
    if isinstance(err, dict) and isinstance(err.get("csv_path"), str):
        err["csv_path"] = "reports/error_analysis.csv"
    figs = cleaned.get("figures")
    if isinstance(figs, list):
        cleaned["figures"] = [f"reports/figures/{Path(str(p)).name}" for p in figs]
    return cleaned


def export_web_model(
    model_path: Path = ROOT / "model.joblib",
    report_path: Path = ROOT / "reports" / "latest_evaluation.json",
    out_path: Path = ROOT / "docs" / "model_weights.json",
) -> Path:
    bundle = joblib.load(model_path)
    hybrid = bundle["hybrid_model"]
    dt = bundle["decision_tree"]
    surr = bundle.get("surrogate_tree") or dt

    vec = hybrid.vectorizer_
    vocab = vec.vocabulary_
    ordered_vocab = sorted(vocab.items(), key=lambda kv: kv[1])
    vocab_terms = [term for term, _ in ordered_vocab]
    idf = vec.idf_
    vocab_idf = [round(float(idf[idx]), 6) for _, idx in ordered_vocab]

    num_dim = int(hybrid._num_dim)
    coefs = hybrid.clf_.coef_[0]
    num_coef = [round(float(x), 6) for x in coefs[:num_dim]]
    char_coefs = coefs[num_dim:]
    vocab_coef = [round(float(char_coefs[idx]), 6) for _, idx in ordered_vocab]

    report = _sanitize_report_for_web(json.loads(report_path.read_text(encoding="utf-8")))
    vn_eval_hyb = (report.get("vn_eval") or {}).get("models", {}).get("hybrid_vn_char_lr", {})

    payload = {
        "version": bundle.get("version", "2.1"),
        "trained_at": bundle.get("trained_at"),
        "feature_names": FEATURE_NAMES,
        "feature_labels_vi": FEATURE_LABELS_VI,
        "shorteners": sorted(SHORTENERS),
        "shortener_hosts": sorted(SHORTENER_HOSTS),
        "multi_part_suffixes": sorted(_MULTI_LEVEL_SUFFIXES, key=len, reverse=True),
        "vn_brand_official_domains": {
            brand: sorted(doms) for brand, doms in VN_BRAND_OFFICIAL_DOMAINS.items()
        },
        "conformal_calibration": bundle.get("conformal_calibration") or {
            "alpha": 0.05,
            "confidence_level": 0.95,
            "tau_low": 0.35,
            "tau_high": 0.65,
        },
        "hybrid": {
            "scaler_mean": [round(float(x), 6) for x in hybrid.scaler_.mean_],
            "scaler_scale": [round(float(x), 6) for x in hybrid.scaler_.scale_],
            "num_coef": num_coef,
            "intercept": round(float(hybrid.clf_.intercept_[0]), 6),
            "ngram_range": [int(hybrid.ngram_range[0]), int(hybrid.ngram_range[1])],
            "vocab_terms": vocab_terms,
            "vocab_idf": vocab_idf,
            "vocab_coef": vocab_coef,
        },
        "decision_tree": _serialize_tree(dt),
        "surrogate_tree": _serialize_tree(surr),
        "meta": {
            "unique_urls": report.get("dataset_summary", {}).get("unique_urls"),
            "unique_registered_domains": report.get("dataset_summary", {}).get("unique_registered_domains"),
            "feature_count_total": report.get("feature_count_total"),
            "cv_summary": bundle.get("cv_summary", {}),
            "vn_eval_hybrid": {
                k: round(float(vn_eval_hyb[k]), 4)
                for k in ("f1_phishing", "pr_auc", "roc_auc", "precision_phishing", "recall_phishing")
                if k in vn_eval_hyb
            },
        },
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    out_path.write_text(payload_json, encoding="utf-8")

    # Sync static benchmark report, figures, offline JS bundle, and stylesheet into docs/ so both HTTP hosting and file:// double-click work identically
    docs_dir = out_path.parent
    report_json = json.dumps(report, ensure_ascii=False, separators=(",", ":"))
    (docs_dir / "evaluation_report.json").write_text(report_json, encoding="utf-8")
    offline_js = (
        "window.SAFELINK_OFFLINE_MODEL="
        + payload_json.replace("</script", "<\\/script")
        + ";\nwindow.SAFELINK_OFFLINE_REPORT="
        + report_json.replace("</script", "<\\/script")
        + ";\n"
    )
    (docs_dir / "offline_data.js").write_text(offline_js, encoding="utf-8")
    figures_src = report_path.parent / "figures"
    figures_dst = docs_dir / "figures"
    figures_dst.mkdir(parents=True, exist_ok=True)
    for fig_name in (
        "model_comparison.png",
        "roc_pr_curves.png",
        "ablation_vn_features.png",
        "confusion_matrix_comparison.png",
    ):
        src_fig = figures_src / fig_name
        if src_fig.exists():
            shutil.copy2(src_fig, figures_dst / fig_name)
    style_src = ROOT / "static" / "style.css"
    if style_src.exists():
        shutil.copy2(style_src, docs_dir / "style.css")

    ext_dir = ROOT / "extension"
    if ext_dir.exists():
        shutil.copy2(out_path, ext_dir / "model_weights.json")
        engine_js = ROOT / "docs" / "safelink_engine.js"
        if engine_js.exists():
            shutil.copy2(engine_js, ext_dir / "safelink_engine.js")
    return out_path


if __name__ == "__main__":
    dest = export_web_model()
    print(f"Exported compact web model to {dest} ({dest.stat().st_size / 1024:.1f} KB)")
