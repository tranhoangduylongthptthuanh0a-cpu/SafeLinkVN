"""Offline Live Learning Lab blueprint for SafeLink VN (Zero network requests)."""

from collections import Counter, OrderedDict, defaultdict
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import uuid
from urllib.parse import urlsplit

from flask import Blueprint, current_app, jsonify, render_template, request
import joblib
import numpy as np
from scipy.sparse import csr_matrix, hstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score
from sklearn.model_selection import StratifiedGroupKFold, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier

from feature_extraction import (
    BASE_FEATURE_NAMES,
    FEATURE_LABELS_VI,
    FEATURE_NAMES,
    VN_FEATURE_NAMES,
    defang_url,
    extract_features,
    get_registered_domain,
    inspect_url_anatomy,
    strip_scheme_for_ngram,
)
from models import CharNgramURLClassifier, HybridURLClassifier
from train_model import (
    _compute_conformal_calibration,
    _recall_at_max_fpr,
    _safe_scores,
    load_rows,
)

ROOT = Path(__file__).resolve().parent
lab_bp = Blueprint("pipeline_lab", __name__)

MODEL_NAMES_VI = {
    "hybrid_vn_char_lr": "Mô hình kết hợp (24 dấu hiệu + đọc từng mảnh chữ)",
    "char_ngram_lr": "Chỉ đọc mảnh ghép chữ cái",
    "logistic_regression": "Cộng điểm tuyến tính (chỉ dùng số đo)",
    "decision_tree": "Cây hỏi - đáp (Decision Tree)",
    "random_forest": "Nhiều cây hỏi - đáp bỏ phiếu",
}

_CSV_LOCK = threading.Lock()
_CSV_CACHE: dict[str, object] = {"sig": None, "data": None}

_FEATURE_LOCK = threading.Lock()
_FEATURE_CACHE: dict[str, object] = {"sig": None, "data": None}

_PROD_LOCK = threading.Lock()
_PROD_CACHE: dict[str, object] = {"sig": None, "bundle": None}

_JOB_LOCK = threading.Lock()
_JOBS: OrderedDict[str, dict] = OrderedDict()
_SANDBOX_MODELS: OrderedDict[str, dict] = OrderedDict()
_MAX_JOBS = 20
_MAX_SANDBOX_MODELS = 5
_FULL_TRAIN_LOCK = threading.Lock()
_FULL_TRAIN_ACTIVE = False


class _SandboxCharNgramClassifier(CharNgramURLClassifier):
    """CharNgramURLClassifier supporting interactive regularization strength C."""

    def __init__(self, ngram_range: tuple[int, int] = (3, 5), max_features: int = 3000, c_reg: float = 1.0):
        super().__init__(ngram_range=ngram_range, max_features=max_features)
        self.c_reg = float(c_reg)

    def fit(self, urls, y):
        self.classes_ = np.array([0, 1])
        texts = [strip_scheme_for_ngram(u) for u in urls]
        self.vectorizer_ = TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=self.ngram_range,
            max_features=self.max_features,
            sublinear_tf=True,
        )
        X_char = self.vectorizer_.fit_transform(texts)
        self.clf_ = LogisticRegression(
            C=self.c_reg, max_iter=1000, class_weight="balanced", random_state=42
        )
        self.clf_.fit(X_char, y)
        return self


class _SandboxHybridClassifier(HybridURLClassifier):
    """HybridURLClassifier supporting interactive regularization strength C & feature subsets."""

    def __init__(
        self,
        feature_names: list[str] | None = None,
        ngram_range: tuple[int, int] = (3, 5),
        max_features: int = 3000,
        c_reg: float = 1.0,
    ):
        super().__init__(feature_names=feature_names, ngram_range=ngram_range, max_features=max_features)
        self.c_reg = float(c_reg)

    def fit(self, urls, y, X_num=None):
        self.classes_ = np.array([0, 1])
        X_numeric = self._to_numeric_matrix(urls, X_num=X_num)
        self.scaler_ = StandardScaler()
        X_scaled = csr_matrix(self.scaler_.fit_transform(X_numeric))

        texts = [strip_scheme_for_ngram(u) for u in urls]
        self.vectorizer_ = TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=self.ngram_range,
            max_features=self.max_features,
            sublinear_tf=True,
        )
        X_char = self.vectorizer_.fit_transform(texts)
        self._num_dim = X_numeric.shape[1]

        X_combined = hstack([X_scaled, X_char], format="csr")
        self.clf_ = LogisticRegression(
            C=self.c_reg, max_iter=1000, class_weight="balanced", random_state=42
        )
        self.clf_.fit(X_combined, y)
        return self


def _get_paths() -> dict[str, Path]:
    report_path = Path(current_app.config.get("REPORT_PATH", ROOT / "reports" / "latest_evaluation.json"))
    model_path = Path(current_app.config.get("MODEL_PATH", ROOT / "model.joblib"))
    data_path = Path(current_app.config.get("DATA_PATH", ROOT / "data" / "urls.csv"))
    vn_eval_path = Path(current_app.config.get("VN_EVAL_PATH", ROOT / "data" / "vn_eval.csv"))
    manifest_path = data_path.parent / "dataset_manifest.json"
    vn_manifest_path = vn_eval_path.parent / "vn_eval_manifest.json"
    return {
        "report_path": report_path,
        "model_path": model_path,
        "data_path": data_path,
        "vn_eval_path": vn_eval_path,
        "manifest_path": manifest_path,
        "vn_manifest_path": vn_manifest_path,
    }


def _file_sig(path: Path) -> tuple[str, float] | None:
    return (str(path), path.stat().st_mtime) if path.exists() else None


def _read_csv_light(csv_path: Path) -> list[dict]:
    if not csv_path.exists():
        return []
    rows = []
    seen = set()
    with csv_path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        for row in reader:
            url = (row.get("url") or "").strip()
            if not url or url in seen:
                continue
            seen.add(url)
            try:
                label = int((row.get("label") or "").strip())
            except ValueError:
                continue
            source = (row.get("source") or "").strip()
            source_date = (row.get("source_date") or "").strip()
            year = source_date[:4] if len(source_date) >= 4 and source_date[:4].isdigit() else "Khác"
            try:
                reg_domain = get_registered_domain(url)
            except ValueError:
                reg_domain = ""
            scheme = urlsplit(url).scheme.lower()
            rows.append({
                "url": url,
                "defanged_url": defang_url(url),
                "label": label,
                "source": source,
                "source_date": source_date,
                "year": year,
                "registered_domain": reg_domain,
                "uses_https": scheme == "https",
            })
    return rows


def _get_csv_rows_light(paths: dict[str, Path]) -> dict[str, list[dict]]:
    data_path = paths["data_path"]
    vn_eval_path = paths["vn_eval_path"]
    sig = (_file_sig(data_path), _file_sig(vn_eval_path))
    with _CSV_LOCK:
        if _CSV_CACHE["sig"] == sig and _CSV_CACHE["data"] is not None:
            return _CSV_CACHE["data"]  # type: ignore[return-value]
        train_rows = _read_csv_light(data_path)
        vn_rows = _read_csv_light(vn_eval_path)
        payload = {"train": train_rows, "vn_eval": vn_rows}
        _CSV_CACHE["sig"] = sig
        _CSV_CACHE["data"] = payload
        return payload


def _get_feature_cache(data_path: Path, vn_eval_path: Path) -> dict:
    sig = (_file_sig(data_path), _file_sig(vn_eval_path))
    with _FEATURE_LOCK:
        if _FEATURE_CACHE["sig"] == sig and _FEATURE_CACHE["data"] is not None:
            return _FEATURE_CACHE["data"]  # type: ignore[return-value]

        train_rows = load_rows(data_path)
        X_train = np.array(
            [[r["features"][name] for name in FEATURE_NAMES] for r in train_rows],
            dtype=float,
        )
        y_train = np.array([r["label"] for r in train_rows], dtype=int)
        urls_train = np.array([r["url"] for r in train_rows])
        groups_train = np.array([r["domain"] for r in train_rows])

        if vn_eval_path.exists():
            vn_rows_raw = load_rows(vn_eval_path, min_rows=4, min_domains=2, min_per_class=2)
            train_domain_set = set(groups_train)
            vn_rows = [r for r in vn_rows_raw if r["domain"] not in train_domain_set]
            X_vn = np.array(
                [[r["features"][name] for name in FEATURE_NAMES] for r in vn_rows],
                dtype=float,
            ) if vn_rows else np.empty((0, len(FEATURE_NAMES)), dtype=float)
            y_vn = np.array([r["label"] for r in vn_rows], dtype=int) if vn_rows else np.empty(0, dtype=int)
            urls_vn = np.array([r["url"] for r in vn_rows]) if vn_rows else np.empty(0, dtype=str)
        else:
            X_vn = np.empty((0, len(FEATURE_NAMES)), dtype=float)
            y_vn = np.empty(0, dtype=int)
            urls_vn = np.empty(0, dtype=str)

        # Build default 1-fold eTLD+1 validation probabilities for immediate Conformal slider usage
        n_splits = min(5, max(2, len(set(groups_train))))
        sgkf = StratifiedGroupKFold(n_splits=n_splits)
        tr_idx, val_idx = next(sgkf.split(X_train, y_train, groups_train))
        default_clf = _SandboxHybridClassifier(feature_names=FEATURE_NAMES, c_reg=1.0)
        default_clf.fit(urls_train[tr_idx].tolist(), y_train[tr_idx], X_num=X_train[tr_idx])
        p_val_default = _extract_pos_probs(
            default_clf,
            default_clf.predict_proba(urls_train[val_idx].tolist(), X_num=X_train[val_idx]),
        )
        y_val_default = y_train[val_idx]

        cache = {
            "X_train_24": X_train,
            "y_train": y_train,
            "urls_train": urls_train,
            "groups_train": groups_train,
            "X_vn_24": X_vn,
            "y_vn": y_vn,
            "urls_vn": urls_vn,
            "y_val_default": y_val_default,
            "p_val_default": p_val_default,
        }
        _FEATURE_CACHE["sig"] = sig
        _FEATURE_CACHE["data"] = cache
        return cache


def _extract_pos_probs(clf, proba_matrix: np.ndarray) -> np.ndarray:
    classes = list(clf.classes_)
    return proba_matrix[:, classes.index(1)] if 1 in classes else np.zeros(len(proba_matrix), dtype=float)


def _compute_conformal_for_lab(y_true: np.ndarray, probs: np.ndarray, alpha: float = 0.05) -> dict:
    """Split Conformal for interactive alpha sweeps; collapses Abstain cleanly to midpoint once bounds cross."""
    p0 = np.sort(probs[y_true == 0])
    p1 = np.sort(probs[y_true == 1])
    q_high_idx = min(len(p0) - 1, int(np.ceil((len(p0) + 1) * (1.0 - alpha))) - 1) if len(p0) else 0
    raw_high = float(p0[max(0, q_high_idx)]) if len(p0) else 0.65
    q_low_idx = max(0, int(np.floor((len(p1) + 1) * alpha)) - 1) if len(p1) else 0
    raw_low = float(p1[min(len(p1) - 1, q_low_idx)]) if len(p1) else 0.35

    if raw_low < raw_high:
        return _compute_conformal_calibration(y_true, probs, alpha=alpha)

    mid = round(0.5 * (raw_low + raw_high), 4)
    pred = (probs >= mid).astype(int)
    sel_prec = float(precision_score(y_true, pred, pos_label=1, zero_division=0))
    sel_rec = float(recall_score(y_true, pred, pos_label=1, zero_division=0))
    sel_f1 = float(f1_score(y_true, pred, pos_label=1, zero_division=0))
    cm = confusion_matrix(y_true, pred, labels=[0, 1])
    tn, fp, fn, tp = int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1])
    sel_fpr = float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0
    sel_fnr = float(fn / (fn + tp)) if (fn + tp) > 0 else 0.0
    return {
        "method": "Class-Conditional Split Conformal Calibration (Midpoint Crossover)",
        "alpha": alpha,
        "confidence_level": round(1.0 - alpha, 4),
        "tau_low": mid,
        "tau_high": mid,
        "coverage_rate": 1.0,
        "abstain_rate": 0.0,
        "selective_precision": round(sel_prec, 4),
        "selective_recall": round(sel_rec, 4),
        "selective_f1": round(sel_f1, 4),
        "selective_fpr": round(sel_fpr, 4),
        "selective_fnr": round(sel_fnr, 4),
    }


def _compute_histogram(y_true: np.ndarray, probs: np.ndarray, n_bins: int = 20) -> dict:
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    benign_probs = probs[y_true == 0]
    phish_probs = probs[y_true == 1]
    b_counts, _ = np.histogram(benign_probs, bins=edges)
    p_counts, _ = np.histogram(phish_probs, bins=edges)
    return {
        "n_bins": n_bins,
        "edges": [round(float(x), 3) for x in edges],
        "benign_counts": [int(x) for x in b_counts],
        "phish_counts": [int(x) for x in p_counts],
        "benign_total": int(len(benign_probs)),
        "phish_total": int(len(phish_probs)),
    }


def _load_prod_bundle(model_path: Path) -> dict | None:
    sig = _file_sig(model_path)
    if sig is None:
        return None
    with _PROD_LOCK:
        if _PROD_CACHE["sig"] == sig and _PROD_CACHE["bundle"] is not None:
            return _PROD_CACHE["bundle"]  # type: ignore[return-value]
        bundle = joblib.load(model_path)
        _PROD_CACHE["sig"] = sig
        _PROD_CACHE["bundle"] = bundle
        return bundle


def _now_hms() -> str:
    return time.strftime("%H:%M:%S")


def _create_job(kind: str, config: dict, stage_names: list[str]) -> str:
    job_id = uuid.uuid4().hex[:12]
    stages = [{"name": name, "status": "pending", "duration_ms": None} for name in stage_names]
    with _JOB_LOCK:
        _JOBS[job_id] = {
            "job_id": job_id,
            "kind": kind,
            "status": "running",
            "progress_pct": 0,
            "current_stage": 0,
            "stages": stages,
            "logs": [f"[{_now_hms()}] Khởi tạo tác vụ {kind}..."],
            "config": config,
            "result": None,
            "error": None,
            "created_at": time.time(),
        }
        while len(_JOBS) > _MAX_JOBS:
            oldest_id, _ = _JOBS.popitem(last=False)
            _SANDBOX_MODELS.pop(oldest_id, None)
    return job_id


def _update_job(
    job_id: str,
    *,
    stage_idx: int | None = None,
    stage_status: str | None = None,
    stage_ms: float | None = None,
    progress_pct: int | None = None,
    log_msg: str | None = None,
    status: str | None = None,
    result: dict | None = None,
    error: str | None = None,
) -> None:
    with _JOB_LOCK:
        job = _JOBS.get(job_id)
        if not job:
            return
        if stage_idx is not None and 0 <= stage_idx < len(job["stages"]):
            job["current_stage"] = stage_idx
            if stage_status is not None:
                job["stages"][stage_idx]["status"] = stage_status
            if stage_ms is not None:
                job["stages"][stage_idx]["duration_ms"] = round(stage_ms, 1)
        if progress_pct is not None:
            job["progress_pct"] = max(0, min(100, int(progress_pct)))
        if log_msg:
            job["logs"].append(f"[{_now_hms()}] {log_msg}")
            if len(job["logs"]) > 200:
                job["logs"] = job["logs"][-200:]
        if status is not None:
            job["status"] = status
        if result is not None:
            job["result"] = result
        if error is not None:
            job["error"] = error


def _format_eval_metrics(y_true: np.ndarray, y_prob: np.ndarray) -> dict:
    y_pred = (y_prob >= 0.5).astype(int)
    scores = _safe_scores(y_true, y_pred, y_prob)
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1]).tolist()
    return {
        "n": int(len(y_true)),
        "f1": round(scores["f1_phishing"], 4) if scores["f1_phishing"] is not None else None,
        "precision": round(scores["precision_phishing"], 4) if scores["precision_phishing"] is not None else None,
        "recall": round(scores["recall_phishing"], 4) if scores["recall_phishing"] is not None else None,
        "balanced_accuracy": round(scores["balanced_accuracy"], 4) if scores["balanced_accuracy"] is not None else None,
        "pr_auc": round(scores["pr_auc"], 4) if scores["pr_auc"] is not None else None,
        "roc_auc": round(scores["roc_auc"], 4) if scores["roc_auc"] is not None else None,
        "recall_at_fpr_5pct": _recall_at_max_fpr(y_true, y_prob, 0.05),
        "confusion_matrix": cm,
    }


def _extract_top_features(model_type: str, clf, active_names: list[str]) -> list[dict]:
    items = []
    if model_type in ("decision_tree", "random_forest"):
        importances = getattr(clf, "feature_importances_", None)
        if importances is not None:
            pairs = sorted(zip(active_names, importances), key=lambda kv: -kv[1])[:8]
            for name, val in pairs:
                items.append({
                    "feature": name,
                    "label_vi": FEATURE_LABELS_VI.get(name, name),
                    "score": round(float(val), 4),
                    "direction": "importance",
                })
    elif model_type == "logistic_regression":
        inner = clf.named_steps["clf"]
        coefs = inner.coef_[0]
        pairs = sorted(zip(active_names, coefs), key=lambda kv: -abs(kv[1]))[:8]
        for name, val in pairs:
            items.append({
                "feature": name,
                "label_vi": FEATURE_LABELS_VI.get(name, name),
                "score": round(float(val), 4),
                "direction": "risk" if val >= 0 else "safe",
            })
    elif model_type == "hybrid_vn_char_lr":
        coefs = clf.clf_.coef_[0][: len(active_names)]
        pairs = sorted(zip(active_names, coefs), key=lambda kv: -abs(kv[1]))[:8]
        for name, val in pairs:
            items.append({
                "feature": name,
                "label_vi": FEATURE_LABELS_VI.get(name, name),
                "score": round(float(val), 4),
                "direction": "risk" if val >= 0 else "safe",
            })
    elif model_type == "char_ngram_lr":
        vocab_inv = {idx: tok for tok, idx in clf.vectorizer_.vocabulary_.items()}
        coefs = clf.clf_.coef_[0]
        ranked = sorted(enumerate(coefs), key=lambda kv: -abs(kv[1]))[:8]
        for idx, val in ranked:
            tok = vocab_inv.get(idx, "").strip()
            items.append({
                "feature": tok,
                "label_vi": f'Cụm ký tự "{tok}"',
                "score": round(float(val), 4),
                "direction": "risk" if val >= 0 else "safe",
            })
    return items


@lab_bp.get("/pipeline-lab")
def pipeline_lab_page():
    return render_template("pipeline_lab.html")


@lab_bp.get("/api/lab/overview")
def lab_overview():
    paths = _get_paths()
    csv_data = _get_csv_rows_light(paths)
    train_rows = csv_data["train"]
    vn_rows = csv_data["vn_eval"]

    source_counts: dict[str, dict[str, int]] = {}
    year_counts: dict[str, dict[str, int]] = {}
    for row in train_rows:
        src = row["source"] or "Khác"
        s_bucket = source_counts.setdefault(src, {"benign": 0, "phishing": 0, "total": 0})
        s_bucket["total"] += 1
        s_bucket["phishing" if row["label"] == 1 else "benign"] += 1

        yr = row["year"]
        y_bucket = year_counts.setdefault(yr, {"benign": 0, "phishing": 0, "total": 0})
        y_bucket["total"] += 1
        y_bucket["phishing" if row["label"] == 1 else "benign"] += 1

    for row in vn_rows:
        src = f"{row['source']} (VN Eval)"
        s_bucket = source_counts.setdefault(src, {"benign": 0, "phishing": 0, "total": 0})
        s_bucket["total"] += 1
        s_bucket["phishing" if row["label"] == 1 else "benign"] += 1

    train_domains = {r["registered_domain"] for r in train_rows if r["registered_domain"]}
    vn_domains = {r["registered_domain"] for r in vn_rows if r["registered_domain"]}

    manifest = json.loads(paths["manifest_path"].read_text(encoding="utf-8")) if paths["manifest_path"].exists() else {}
    vn_manifest = json.loads(paths["vn_manifest_path"].read_text(encoding="utf-8")) if paths["vn_manifest_path"].exists() else {}
    report = json.loads(paths["report_path"].read_text(encoding="utf-8")) if paths["report_path"].exists() else {}

    bias = manifest.get("bias_audit") or {}
    return jsonify({
        "dataset": {
            "train_total": len(train_rows),
            "train_benign": sum(1 for r in train_rows if r["label"] == 0),
            "train_phishing": sum(1 for r in train_rows if r["label"] == 1),
            "train_unique_domains": len(train_domains),
            "vn_eval_total": len(vn_rows),
            "vn_eval_benign": sum(1 for r in vn_rows if r["label"] == 0),
            "vn_eval_phishing": sum(1 for r in vn_rows if r["label"] == 1),
            "vn_eval_unique_domains": len(vn_domains),
            "domain_overlap_train_vn": len(train_domains & vn_domains),
            "duplicates_removed": manifest.get("duplicates_removed", 0),
            "label_conflicts_removed": manifest.get("label_conflicts_removed", 0),
        },
        "bias_audit": bias,
        "phiusiil_reference": {
            "note": "Đối chứng kiểm toán PhiUSIIL (bị loại bỏ khỏi SafeLink VN do thiên lệch lối tắt 100%).",
            "benign_https_rate": 1.0,
            "phishing_https_rate": 0.51,
            "benign_non_root_path_rate": 0.0,
            "phishing_non_root_path_rate": 0.99,
        },
        "sources": [{"source": k, **v} for k, v in sorted(source_counts.items())],
        "years": [{"year": k, **v} for k, v in sorted(year_counts.items())],
        "provenance": {
            "dataset_sha256": manifest.get("output_sha256"),
            "vn_eval_sha256": vn_manifest.get("output_sha256"),
            "input_files": manifest.get("input_files", []),
        },
        "report_available": bool(report),
        "trained_at": report.get("trained_at"),
        "cv_models": report.get("cv_models", {}),
        "ablation_vn_features": report.get("ablation_vn_features", {}),
        "conformal_calibration": report.get("conformal_calibration", {}),
        "temporal_drift": report.get("temporal_drift"),
        "adversarial_suite": report.get("adversarial_suite", {}),
        "stress_suite": report.get("stress_suite", {}),
        "vn_eval_report": report.get("vn_eval", {}),
    })


@lab_bp.get("/api/lab/dataset-sample")
def lab_dataset_sample():
    paths = _get_paths()
    csv_data = _get_csv_rows_light(paths)

    dataset_key = request.args.get("dataset", "train").strip()
    if dataset_key not in ("train", "vn_eval"):
        dataset_key = "train"
    source_filter = request.args.get("source", "all").strip()
    label_filter = request.args.get("label", "all").strip()

    try:
        limit = max(1, min(30, int(request.args.get("limit", "10"))))
    except ValueError:
        limit = 10
    try:
        offset = max(0, int(request.args.get("offset", "0")))
    except ValueError:
        offset = 0

    rows = csv_data[dataset_key]
    available_sources = sorted({r["source"] for r in rows if r["source"]})

    filtered = []
    for r in rows:
        if source_filter != "all" and r["source"] != source_filter:
            continue
        if label_filter in ("0", "1") and r["label"] != int(label_filter):
            continue
        filtered.append(r)

    page = filtered[offset : offset + limit]
    return jsonify({
        "dataset": dataset_key,
        "available_sources": available_sources,
        "total_matched": len(filtered),
        "offset": offset,
        "limit": limit,
        "rows": [
            {
                "defanged_url": r["defanged_url"],
                "registered_domain": r["registered_domain"],
                "label": r["label"],
                "source": r["source"],
                "source_date": r["source_date"],
                "uses_https": r["uses_https"],
            }
            for r in page
        ],
    })


@lab_bp.post("/api/lab/split-demo")
def lab_split_demo():
    payload = request.get_json(silent=True) or {}
    try:
        seed = max(0, min(99999, int(payload.get("seed", 42))))
    except (TypeError, ValueError):
        seed = 42

    paths = _get_paths()
    train_rows = _get_csv_rows_light(paths)["train"]
    if len(train_rows) < 10:
        return jsonify({"error": "Tập dữ liệu không đủ dòng để mô phỏng chia tách."}), 400

    y = np.array([r["label"] for r in train_rows], dtype=int)
    domains = np.array([r["registered_domain"] or f"row-{i}" for i, r in enumerate(train_rows)])
    indices = np.arange(len(train_rows))

    # 1. Leaky random 80/20 stratified split
    tr_rand, te_rand = train_test_split(indices, test_size=0.2, stratify=y, random_state=seed)
    rand_tr_counts = Counter(domains[tr_rand])
    rand_te_counts = Counter(domains[te_rand])
    leaked_domain_set = set(rand_tr_counts.keys()) & set(rand_te_counts.keys())
    random_leaked_test_rows = sum(rand_te_counts[d] for d in leaked_domain_set)

    top_leaked = sorted(
        (
            {
                "domain": d,
                "train_count": int(rand_tr_counts[d]),
                "test_count": int(rand_te_counts[d]),
            }
            for d in leaked_domain_set
        ),
        key=lambda item: -(item["test_count"] + item["train_count"]),
    )[:5]

    # 2. SafeLink VN StratifiedGroupKFold by eTLD+1
    n_splits = min(5, max(2, len(set(domains))))
    sgkf = StratifiedGroupKFold(n_splits=n_splits)
    tr_grp, te_grp = next(sgkf.split(indices, y, domains))
    grp_tr_domains = set(domains[tr_grp])
    grp_te_domains = set(domains[te_grp])
    group_leaked = grp_tr_domains & grp_te_domains

    return jsonify({
        "seed": seed,
        "total_rows": len(train_rows),
        "total_unique_domains": len(set(domains)),
        "random_split": {
            "train_rows": int(len(tr_rand)),
            "test_rows": int(len(te_rand)),
            "leaked_domains": int(len(leaked_domain_set)),
            "leaked_test_rows": int(random_leaked_test_rows),
            "leaked_test_pct": round(100.0 * random_leaked_test_rows / max(1, len(te_rand)), 2),
            "top_leaked_examples": top_leaked,
        },
        "group_split": {
            "n_splits": n_splits,
            "train_rows": int(len(tr_grp)),
            "test_rows": int(len(te_grp)),
            "leaked_domains": int(len(group_leaked)),
            "leaked_test_rows": 0 if not group_leaked else sum(1 for d in domains[te_grp] if d in group_leaked),
            "leaked_test_pct": 0.0,
        },
    })


@lab_bp.post("/api/lab/feature-inspect")
def lab_feature_inspect():
    payload = request.get_json(silent=True) or {}
    url = str(payload.get("url", "")).strip()
    if not url:
        return jsonify({"error": "Hãy nhập chuỗi URL bắt đầu bằng http:// hoặc https://."}), 400
    try:
        features = extract_features(url)
        anatomy = inspect_url_anatomy(url)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    clean_text = strip_scheme_for_ngram(url)
    padded = f" {clean_text} "
    raw_ngrams: list[str] = []
    seen_ng = set()
    for n in (3, 4, 5):
        for i in range(max(0, len(padded) - n + 1)):
            tok = padded[i : i + n].strip()
            if len(tok) >= 3 and tok not in seen_ng:
                seen_ng.add(tok)
                raw_ngrams.append(tok)
                if len(raw_ngrams) >= 24:
                    break
        if len(raw_ngrams) >= 24:
            break

    weighted_ngrams: list[dict] = []
    paths = _get_paths()
    bundle = _load_prod_bundle(paths["model_path"])
    if bundle and bundle.get("hybrid_model") is not None:
        try:
            vector = [features[name] for name in (bundle.get("feature_names") or FEATURE_NAMES)]
            zbb = bundle["hybrid_model"].explain_zero_blackbox(url, X_num=[vector], top_k=6)
            weighted_ngrams = [
                {"ngram": x["ngram"], "contribution": x["contribution"]}
                for x in (zbb.get("top_ngrams", [])[:4] + zbb.get("safe_ngrams", [])[:4])
            ]
        except Exception:
            weighted_ngrams = []

    base_items = [
        {
            "name": name,
            "label_vi": FEATURE_LABELS_VI.get(name, name),
            "value": round(float(features[name]), 4) if isinstance(features[name], float) else int(features[name]),
        }
        for name in BASE_FEATURE_NAMES
    ]
    vn_items = [
        {
            "name": name,
            "label_vi": FEATURE_LABELS_VI.get(name, name),
            "value": round(float(features[name]), 4) if isinstance(features[name], float) else int(features[name]),
        }
        for name in VN_FEATURE_NAMES
    ]

    return jsonify({
        "url": url,
        "anatomy": anatomy,
        "scheme_stripped_text": clean_text,
        "base_16": base_items,
        "vn_8": vn_items,
        "char_ngrams_preview": raw_ngrams,
        "weighted_ngrams": weighted_ngrams,
    })


def _run_sandbox_worker(
    job_id: str,
    cfg: dict,
    data_path: Path,
    vn_eval_path: Path,
) -> None:
    try:
        # Stage 1: Load data & feature cache
        t0 = time.perf_counter()
        _update_job(
            job_id,
            stage_idx=0,
            stage_status="running",
            progress_pct=10,
            log_msg="Đang mở kho dữ liệu đường link mẫu đã làm sạch...",
        )
        cache = _get_feature_cache(data_path, vn_eval_path)
        X_all_24: np.ndarray = cache["X_train_24"]
        y_all: np.ndarray = cache["y_train"]
        urls_all: np.ndarray = cache["urls_train"]
        groups_all: np.ndarray = cache["groups_train"]
        X_vn_24: np.ndarray = cache["X_vn_24"]
        y_vn: np.ndarray = cache["y_vn"]
        urls_vn: np.ndarray = cache["urls_vn"]

        d_ms = (time.perf_counter() - t0) * 1000
        _update_job(
            job_id,
            stage_idx=0,
            stage_status="done",
            stage_ms=d_ms,
            progress_pct=20,
            log_msg=f"Đã mở {len(y_all):,} đường link để học và {len(y_vn):,} đường link Việt Nam để thi riêng ({d_ms:.0f} ms).",
        )

        # Stage 2: Split train/val
        t1 = time.perf_counter()
        _update_job(
            job_id,
            stage_idx=1,
            stage_status="running",
            progress_pct=30,
            log_msg=(
                "Đang chia 80% học / 20% thi sao cho cùng một trang web không xuất hiện ở cả hai bên..."
                if cfg["split_strategy"] == "group_etld1"
                else "Đang chia ngẫu nhiên 80/20 (cố ý để các trang giống nhau có thể lọt đề)..."
            ),
        )
        indices = np.arange(len(y_all))
        if cfg["split_strategy"] == "group_etld1":
            n_splits = min(5, max(2, len(set(groups_all))))
            sgkf = StratifiedGroupKFold(n_splits=n_splits)
            tr_idx, val_idx = next(sgkf.split(indices, y_all, groups_all))
        else:
            tr_idx, val_idx = train_test_split(
                indices, test_size=0.2, stratify=y_all, random_state=cfg["seed"]
            )
        leaked_domains = len(set(groups_all[tr_idx]) & set(groups_all[val_idx]))
        s_ms = (time.perf_counter() - t1) * 1000
        _update_job(
            job_id,
            stage_idx=1,
            stage_status="done",
            stage_ms=s_ms,
            progress_pct=40,
            log_msg=(
                f"Chia xong: {len(tr_idx):,} link học, {len(val_idx):,} link thi thử | "
                f"Số trang web bị lọt sang đề thi = {leaked_domains} ({s_ms:.0f} ms)."
            ),
        )

        # Stage 3: Select feature matrix
        t2 = time.perf_counter()
        _update_job(
            job_id,
            stage_idx=2,
            stage_status="running",
            progress_pct=50,
            log_msg=(
                "Đang chọn đủ 24 dấu hiệu (16 dấu hiệu chung + 8 dấu hiệu tiếng Việt)..."
                if cfg["feature_set"] == "full_24"
                else "Đang giữ lại 16 dấu hiệu chung (bỏ qua 8 dấu hiệu tiếng Việt)..."
            ),
        )
        if cfg["feature_set"] == "base_16":
            active_names = list(BASE_FEATURE_NAMES)
            col_idx = [FEATURE_NAMES.index(n) for n in active_names]
            X_use = X_all_24[:, col_idx]
            X_vn_use = X_vn_24[:, col_idx] if len(X_vn_24) else X_vn_24
        else:
            active_names = list(FEATURE_NAMES)
            X_use = X_all_24
            X_vn_use = X_vn_24

        f_ms = (time.perf_counter() - t2) * 1000
        ngram_note = " + các mảnh ghép 3–5 chữ cái" if cfg["model_type"] in ("hybrid_vn_char_lr", "char_ngram_lr") else ""
        _update_job(
            job_id,
            stage_idx=2,
            stage_status="done",
            stage_ms=f_ms,
            progress_pct=60,
            log_msg=f"Đã sẵn sàng bảng {len(active_names)} dấu hiệu{ngram_note} ({f_ms:.0f} ms).",
        )

        # Stage 4: Train chosen model
        t3 = time.perf_counter()
        m_label = MODEL_NAMES_VI.get(cfg["model_type"], cfg["model_type"])
        _update_job(
            job_id,
            stage_idx=3,
            stage_status="running",
            progress_pct=70,
            log_msg=f"Đang dạy AI bằng cách: {m_label}...",
        )
        mtype = cfg["model_type"]
        if mtype == "decision_tree":
            clf = DecisionTreeClassifier(
                max_depth=cfg["max_depth"],
                min_samples_leaf=5,
                class_weight="balanced",
                random_state=cfg["seed"],
            )
            clf.fit(X_use[tr_idx], y_all[tr_idx])
            p_tr = _extract_pos_probs(clf, clf.predict_proba(X_use[tr_idx]))
            p_val = _extract_pos_probs(clf, clf.predict_proba(X_use[val_idx]))
            p_vn = _extract_pos_probs(clf, clf.predict_proba(X_vn_use)) if len(y_vn) else np.empty(0)
        elif mtype == "random_forest":
            clf = RandomForestClassifier(
                n_estimators=100,
                max_depth=cfg["max_depth"],
                min_samples_leaf=3,
                class_weight="balanced",
                n_jobs=-1,
                random_state=cfg["seed"],
            )
            clf.fit(X_use[tr_idx], y_all[tr_idx])
            p_tr = _extract_pos_probs(clf, clf.predict_proba(X_use[tr_idx]))
            p_val = _extract_pos_probs(clf, clf.predict_proba(X_use[val_idx]))
            p_vn = _extract_pos_probs(clf, clf.predict_proba(X_vn_use)) if len(y_vn) else np.empty(0)
        elif mtype == "logistic_regression":
            clf = Pipeline([
                ("scaler", StandardScaler()),
                ("clf", LogisticRegression(C=cfg["C"], max_iter=1000, class_weight="balanced", random_state=42)),
            ])
            clf.fit(X_use[tr_idx], y_all[tr_idx])
            p_tr = _extract_pos_probs(clf, clf.predict_proba(X_use[tr_idx]))
            p_val = _extract_pos_probs(clf, clf.predict_proba(X_use[val_idx]))
            p_vn = _extract_pos_probs(clf, clf.predict_proba(X_vn_use)) if len(y_vn) else np.empty(0)
        elif mtype == "char_ngram_lr":
            clf = _SandboxCharNgramClassifier(c_reg=cfg["C"])
            clf.fit(urls_all[tr_idx].tolist(), y_all[tr_idx])
            p_tr = _extract_pos_probs(clf, clf.predict_proba(urls_all[tr_idx].tolist()))
            p_val = _extract_pos_probs(clf, clf.predict_proba(urls_all[val_idx].tolist()))
            p_vn = _extract_pos_probs(clf, clf.predict_proba(urls_vn.tolist())) if len(y_vn) else np.empty(0)
        else:  # hybrid_vn_char_lr
            clf = _SandboxHybridClassifier(feature_names=active_names, c_reg=cfg["C"])
            clf.fit(urls_all[tr_idx].tolist(), y_all[tr_idx], X_num=X_use[tr_idx])
            p_tr = _extract_pos_probs(clf, clf.predict_proba(urls_all[tr_idx].tolist(), X_num=X_use[tr_idx]))
            p_val = _extract_pos_probs(clf, clf.predict_proba(urls_all[val_idx].tolist(), X_num=X_use[val_idx]))
            p_vn = (
                _extract_pos_probs(clf, clf.predict_proba(urls_vn.tolist(), X_num=X_vn_use))
                if len(y_vn)
                else np.empty(0)
            )

        t_ms = (time.perf_counter() - t3) * 1000
        _update_job(
            job_id,
            stage_idx=3,
            stage_status="done",
            stage_ms=t_ms,
            progress_pct=85,
            log_msg=f"AI đã học xong trong {t_ms:.0f} ms.",
        )

        # Stage 5: Evaluate & Conformal Calibration
        t4 = time.perf_counter()
        _update_job(
            job_id,
            stage_idx=4,
            stage_status="running",
            progress_pct=92,
            log_msg=f"Đang chấm điểm đề thi và tính mốc thận trọng (mức sai sót cho phép {int(round(cfg['alpha'] * 100))}%)...",
        )
        train_metrics = _format_eval_metrics(y_all[tr_idx], p_tr)
        val_metrics = _format_eval_metrics(y_all[val_idx], p_val)
        vn_eval_metrics = _format_eval_metrics(y_vn, p_vn) if len(y_vn) else None
        conformal = _compute_conformal_for_lab(y_all[val_idx], p_val, alpha=cfg["alpha"])
        histogram = _compute_histogram(y_all[val_idx], p_val, n_bins=20)
        top_features = _extract_top_features(mtype, clf, active_names)

        with _JOB_LOCK:
            _SANDBOX_MODELS[job_id] = {
                "model_type": mtype,
                "feature_names": active_names,
                "clf": clf,
                "conformal": conformal,
                "y_val": y_all[val_idx],
                "p_val": p_val,
            }
            while len(_SANDBOX_MODELS) > _MAX_SANDBOX_MODELS:
                _SANDBOX_MODELS.popitem(last=False)

        e_ms = (time.perf_counter() - t4) * 1000
        result = {
            "config": cfg,
            "leaked_domains": leaked_domains,
            "train_metrics": train_metrics,
            "val_metrics": val_metrics,
            "vn_eval_metrics": vn_eval_metrics,
            "conformal": conformal,
            "histogram": histogram,
            "top_features": top_features,
            "total_ms": round(d_ms + s_ms + f_ms + t_ms + e_ms, 1),
        }
        val_pct = f"{val_metrics['f1'] * 100:.1f}%" if val_metrics["f1"] is not None else "—"
        vn_pct = f"{vn_eval_metrics['f1'] * 100:.1f}%" if (vn_eval_metrics and vn_eval_metrics["f1"] is not None) else "—"
        _update_job(
            job_id,
            stage_idx=4,
            stage_status="done",
            stage_ms=e_ms,
            progress_pct=100,
            status="done",
            result=result,
            log_msg=(
                f"Xong! Chấm trên đề thi thử đạt {val_pct}, đề Việt Nam riêng đạt {vn_pct}. "
                f"Mốc an toàn ≤ {conformal['tau_low'] * 100:.1f}%, nguy hiểm ≥ {conformal['tau_high'] * 100:.1f}%."
            ),
        )
    except (Exception, SystemExit) as exc:
        _update_job(
            job_id,
            status="error",
            error=str(exc),
            log_msg=f"LỖI khi chạy huấn luyện: {exc}",
        )


@lab_bp.post("/api/lab/train-sandbox")
def lab_train_sandbox():
    payload = request.get_json(silent=True) or {}
    allowed_models = {
        "hybrid_vn_char_lr",
        "char_ngram_lr",
        "logistic_regression",
        "decision_tree",
        "random_forest",
    }
    model_type = str(payload.get("model_type", "hybrid_vn_char_lr")).strip()
    if model_type not in allowed_models:
        return jsonify({"error": f"Thuật toán không hợp lệ: {model_type}"}), 400

    feature_set = str(payload.get("feature_set", "full_24")).strip()
    if feature_set not in ("full_24", "base_16"):
        feature_set = "full_24"

    split_strategy = str(payload.get("split_strategy", "group_etld1")).strip()
    if split_strategy not in ("group_etld1", "random_leaky"):
        split_strategy = "group_etld1"

    try:
        c_val = max(0.1, min(10.0, float(payload.get("C", 1.0))))
    except (TypeError, ValueError):
        c_val = 1.0
    try:
        max_depth = max(2, min(16, int(payload.get("max_depth", 5))))
    except (TypeError, ValueError):
        max_depth = 5
    try:
        alpha = max(0.01, min(0.25, float(payload.get("alpha", 0.05))))
    except (TypeError, ValueError):
        alpha = 0.05
    try:
        seed = max(0, min(99999, int(payload.get("seed", 42))))
    except (TypeError, ValueError):
        seed = 42

    paths = _get_paths()
    if not paths["data_path"].exists():
        return jsonify({"error": "Không tìm thấy data/urls.csv để huấn luyện."}), 503

    cfg = {
        "model_type": model_type,
        "feature_set": feature_set,
        "split_strategy": split_strategy,
        "C": round(c_val, 2),
        "max_depth": max_depth,
        "alpha": round(alpha, 3),
        "seed": seed,
    }
    stage_names = [
        "1. Mở kho dữ liệu mẫu",
        "2. Chia tập học & đề thi thử",
        "3. Tính các dấu hiệu của đường link",
        "4. Dạy AI học mẫu",
        "5. Chấm điểm & chọn ngưỡng an toàn",
    ]
    job_id = _create_job("sandbox_train", cfg, stage_names)
    worker = threading.Thread(
        target=_run_sandbox_worker,
        args=(job_id, cfg, paths["data_path"], paths["vn_eval_path"]),
        daemon=True,
    )
    worker.start()
    return jsonify({"job_id": job_id, "status": "running"})


@lab_bp.get("/api/lab/job/<job_id>")
def lab_job_status(job_id: str):
    with _JOB_LOCK:
        job = _JOBS.get(job_id)
        if not job:
            return jsonify({"error": "Không tìm thấy mã tác vụ này."}), 404
        snapshot = {
            "job_id": job["job_id"],
            "kind": job["kind"],
            "status": job["status"],
            "progress_pct": job["progress_pct"],
            "current_stage": job["current_stage"],
            "stages": [dict(s) for s in job["stages"]],
            "logs": list(job["logs"]),
            "config": job["config"],
            "result": job["result"],
            "error": job["error"],
        }
    return jsonify(snapshot)


@lab_bp.post("/api/lab/sandbox-predict")
def lab_sandbox_predict():
    payload = request.get_json(silent=True) or {}
    job_id = str(payload.get("job_id", "")).strip()
    url = str(payload.get("url", "")).strip()
    if not url:
        return jsonify({"error": "Hãy nhập URL để kiểm tra."}), 400

    with _JOB_LOCK:
        sb = _SANDBOX_MODELS.get(job_id)
    if sb is None:
        return jsonify({"error": "Mô hình sandbox này không còn trong bộ nhớ. Hãy chạy lại huấn luyện."}), 404

    try:
        features = extract_features(url)
        anatomy = inspect_url_anatomy(url)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    active_names = sb["feature_names"]
    vec = [features[name] for name in active_names]
    clf = sb["clf"]
    mtype = sb["model_type"]

    if mtype == "hybrid_vn_char_lr":
        sb_prob = float(_extract_pos_probs(clf, clf.predict_proba([url], X_num=[vec]))[0])
    elif mtype == "char_ngram_lr":
        sb_prob = float(_extract_pos_probs(clf, clf.predict_proba([url]))[0])
    else:
        sb_prob = float(_extract_pos_probs(clf, clf.predict_proba([vec]))[0])

    conf = sb["conformal"]
    tau_low = float(conf["tau_low"])
    tau_high = float(conf["tau_high"])
    sb_zone = "high" if sb_prob >= tau_high else ("low" if sb_prob <= tau_low else "abstain")

    # Compare with production model.joblib if available
    paths = _get_paths()
    prod_bundle = _load_prod_bundle(paths["model_path"])
    prod_out = None
    if prod_bundle and prod_bundle.get("hybrid_model") is not None:
        p_feats = prod_bundle.get("feature_names") or FEATURE_NAMES
        p_vec = [features[n] for n in p_feats]
        hm = prod_bundle["hybrid_model"]
        p_prob = float(_extract_pos_probs(hm, hm.predict_proba([url], X_num=[p_vec]))[0])
        p_conf = prod_bundle.get("conformal_calibration") or {}
        pt_low = float(p_conf.get("tau_low", 0.35))
        pt_high = float(p_conf.get("tau_high", 0.65))
        p_zone = "high" if p_prob >= pt_high else ("low" if p_prob <= pt_low else "abstain")
        prod_out = {
            "score": round(p_prob, 4),
            "zone": p_zone,
            "tau_low": round(pt_low, 4),
            "tau_high": round(pt_high, 4),
        }

    return jsonify({
        "url": url,
        "registered_domain": anatomy["registered_domain"],
        "sandbox": {
            "model_type": mtype,
            "feature_count": len(active_names),
            "score": round(sb_prob, 4),
            "zone": sb_zone,
            "tau_low": round(tau_low, 4),
            "tau_high": round(tau_high, 4),
        },
        "production": prod_out,
    })


@lab_bp.post("/api/lab/conformal-sweep")
def lab_conformal_sweep():
    payload = request.get_json(silent=True) or {}
    try:
        alpha = max(0.01, min(0.25, float(payload.get("alpha", 0.05))))
    except (TypeError, ValueError):
        alpha = 0.05
    job_id = payload.get("job_id")

    y_val = None
    p_val = None
    source_label = "Mô hình kết hợp mặc định (chưa qua tinh chỉnh)"
    if isinstance(job_id, str) and job_id.strip():
        with _JOB_LOCK:
            sb = _SANDBOX_MODELS.get(job_id.strip())
        if sb is not None:
            y_val = sb["y_val"]
            p_val = sb["p_val"]
            m_vi = MODEL_NAMES_VI.get(sb["model_type"], sb["model_type"])
            source_label = f"Mô hình bạn vừa dạy ({m_vi}, {len(sb['feature_names'])} dấu hiệu)"

    if y_val is None or p_val is None:
        paths = _get_paths()
        if not paths["data_path"].exists():
            return jsonify({"error": "Không tìm thấy data/urls.csv."}), 503
        cache = _get_feature_cache(paths["data_path"], paths["vn_eval_path"])
        y_val = cache["y_val_default"]
        p_val = cache["p_val_default"]

    conformal = _compute_conformal_for_lab(y_val, p_val, alpha=alpha)
    histogram = _compute_histogram(y_val, p_val, n_bins=20)
    return jsonify({
        "source_label": source_label,
        "conformal": conformal,
        "histogram": histogram,
    })


def _run_full_pipeline_worker(job_id: str, data_path: Path, vn_eval_path: Path, model_path: Path, report_dir: Path) -> None:
    global _FULL_TRAIN_ACTIVE
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    try:
        _update_job(
            job_id,
            stage_idx=0,
            stage_status="running",
            progress_pct=10,
            log_msg="Đang huấn luyện lại toàn bộ 8 mô hình và kiểm định chéo 5 lần...",
        )
        t0 = time.perf_counter()
        cmd1 = [
            sys.executable,
            str(ROOT / "train_model.py"),
            "--data",
            str(data_path),
            "--vn-eval",
            str(vn_eval_path),
            "--model-out",
            str(model_path),
            "--report-dir",
            str(report_dir),
        ]
        proc1 = subprocess.Popen(
            cmd1,
            cwd=str(ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            env=env,
        )
        assert proc1.stdout is not None
        for line in proc1.stdout:
            text = line.strip()
            if text:
                _update_job(job_id, log_msg=text)
        rc1 = proc1.wait()
        if rc1 != 0:
            raise RuntimeError(f"train_model.py thoát với mã lỗi {rc1}")

        d1 = (time.perf_counter() - t0) * 1000
        _update_job(
            job_id,
            stage_idx=0,
            stage_status="done",
            stage_ms=d1,
            progress_pct=80,
        )
        _update_job(
            job_id,
            stage_idx=1,
            stage_status="running",
            progress_pct=85,
            log_msg="Đang cập nhật bảng trọng số gọn cho giao diện Web và tiện ích trình duyệt...",
        )
        t1 = time.perf_counter()
        cmd2 = [sys.executable, str(ROOT / "scripts" / "export_web_model.py")]
        proc2 = subprocess.Popen(
            cmd2,
            cwd=str(ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            env=env,
        )
        assert proc2.stdout is not None
        for line in proc2.stdout:
            text = line.strip()
            if text:
                _update_job(job_id, log_msg=text)
        rc2 = proc2.wait()
        if rc2 != 0:
            raise RuntimeError(f"export_web_model.py thoát với mã lỗi {rc2}")

        d2 = (time.perf_counter() - t1) * 1000
        with _PROD_LOCK:
            _PROD_CACHE["sig"] = None
            _PROD_CACHE["bundle"] = None
        _update_job(
            job_id,
            stage_idx=1,
            stage_status="done",
            stage_ms=d2,
            progress_pct=100,
            status="done",
            result={"train_ms": round(d1, 1), "export_ms": round(d2, 1)},
            log_msg=f"Hoàn tất tái huấn luyện & đồng bộ mô hình chính thức ({(d1 + d2) / 1000:.1f} giây).",
        )
    except (Exception, SystemExit) as exc:
        _update_job(job_id, status="error", error=str(exc), log_msg=f"LỖI: {exc}")
    finally:
        with _FULL_TRAIN_LOCK:
            _FULL_TRAIN_ACTIVE = False


@lab_bp.post("/api/lab/retrain-full")
def lab_retrain_full():
    global _FULL_TRAIN_ACTIVE
    with _FULL_TRAIN_LOCK:
        if _FULL_TRAIN_ACTIVE:
            return jsonify({"error": "Một tiến trình tái huấn luyện toàn bộ đang chạy. Vui lòng chờ hoàn tất."}), 409
        _FULL_TRAIN_ACTIVE = True

    paths = _get_paths()
    report_dir = paths["report_path"].parent
    job_id = _create_job(
        "full_retrain",
        {"mode": "official_5fold_and_export"},
        [
            "1. Huấn luyện lại 8 mô hình chuẩn",
            "2. Cập nhật dữ liệu cho Web & Tiện ích",
        ],
    )
    worker = threading.Thread(
        target=_run_full_pipeline_worker,
        args=(job_id, paths["data_path"], paths["vn_eval_path"], paths["model_path"], report_dir),
        daemon=True,
    )
    worker.start()
    return jsonify({"job_id": job_id, "status": "running"})
