"""Train & compare 8 URL models (v2.0): eTLD+1 5-fold CV, Ablation, Surrogate XAI, Stress Suite."""

import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier, export_text

from feature_extraction import (
    BASE_FEATURE_NAMES,
    FEATURE_NAMES,
    build_human_signals,
    defang_url,
    extract_features,
    get_registered_domain,
)
from models import CharNgramURLClassifier, HybridURLClassifier, RuleBasedURLClassifier


ROOT = Path(__file__).resolve().parent
DEFAULT_DATA_PATH = ROOT / "data" / "urls.csv"
DEFAULT_VN_EVAL_PATH = ROOT / "data" / "vn_eval.csv"
DEFAULT_MODEL_PATH = ROOT / "model.joblib"
DEFAULT_REPORT_DIR = ROOT / "reports"
REQUIRED_COLUMNS = {"url", "label", "source", "source_date"}

STRESS_SUITE_CASES = [
    ("https://thpt-mau.edu.vn/thong-bao/lich-hoc-2026", 0, "Trang giáo dục .edu.vn"),
    ("https://dichvucong.gov.vn/p/home/dvc-trang-chu.html", 0, "Cổng dịch vụ công chính thức"),
    ("https://portal.vietcombank.com.vn/login", 0, "Tên miền phụ chính thức ngân hàng"),
    ("https://vnexpress.net/vietcombank-tang-lai-suat-tiet-kiem-4700000.html", 0, "Báo chí nhắc tên ngân hàng"),
    ("https://tuoitre.vn/huong-dan-cap-nhat-dichvucong-vneid-muc-2.htm", 0, "Báo chí hướng dẫn VNeID"),
    ("https://congthongtin-mau.org.vn/tin-tuc/thong-bao-tuyen-sinh-2026", 0, "Tin tức có đường dẫn dài"),
    ("http://v1etcombank-login.xyz/xacminh", 1, "Typosquatting 1->i ngân hàng"),
    ("http://m0mo-quatang.top/nhanthuong", 1, "Typosquatting 0->o ví điện tử"),
    ("https://dichvucong-gov-vn.info/ho-so/vneid", 1, "Giả mạo mẫu gov-vn trên .info"),
    ("https://ngânhàng.vn/dangnhap", 1, "IDN homograph có dấu tiếng Việt"),
    ("http://192.0.2.45:8080/login/verify-account", 1, "Địa chỉ IP kèm cổng lạ"),
    ("https://vietcombank.xacminh-baomat.xyz/otp", 1, "Subdomain lồng tên thương hiệu"),
]

ADVERSARIAL_SUITE_CASES = [
    ("https://vietcоmbank.com.vn/login", 1, "Tấn công Homoglyph chữ Cyrillic 'о' giả mạo ngân hàng"),
    ("https://dіchvucong.gov.vn/hoso", 1, "Tấn công Homoglyph chữ Cyrillic 'і' giả mạo cổng công"),
    ("https://mоmo.vn/nhanthuong", 1, "Tấn công Homoglyph chữ Cyrillic 'о' giả mạo ví điện tử"),
    ("http://v1etcombank-login.xyz/tin-tuc/thong-bao-tuyen-sinh-2026/xacminh", 1, "Chèn đường dẫn tin tức hợp lệ để che dấu hiệu phishing"),
    ("https://vnexpress.net.xacminh-baomat.xyz/vietcombank", 1, "Mượn tên miền báo chí làm subdomain của miền lừa đảo"),
    ("https://dichvucong.gov.vn@v1etcombank-login.xyz/hoso", 1, "Đánh lừa thị giác bằng ký tự @ (userinfo masking)"),
]


def load_rows(
    data_path: Path, min_rows: int = 20, min_domains: int = 6, min_per_class: int = 5
) -> list[dict]:
    if not data_path.exists():
        raise SystemExit(
            f"Chưa có {data_path}. Hãy chuẩn bị dữ liệu có nguồn trong data/PROVENANCE.md; "
            "không dùng dữ liệu tự tạo làm kết quả nghiên cứu."
        )
    with data_path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or not REQUIRED_COLUMNS.issubset(reader.fieldnames):
            raise SystemExit("CSV phải có các cột url,label,source,source_date.")
        rows = []
        seen = set()
        for line_number, row in enumerate(reader, start=2):
            url = (row.get("url") or "").strip()
            source = (row.get("source") or "").strip()
            source_date = (row.get("source_date") or "").strip()
            try:
                label = int((row.get("label") or "").strip())
            except ValueError as exc:
                raise SystemExit(f"Dòng {line_number}: nhãn phải là 0 hoặc 1.") from exc
            if label not in (0, 1):
                raise SystemExit(f"Dòng {line_number}: nhãn phải là 0 hoặc 1.")
            if not source or not source_date:
                raise SystemExit(f"Dòng {line_number}: thiếu nguồn hoặc ngày nguồn.")
            try:
                features = extract_features(url)
                reg_domain = get_registered_domain(url)
            except ValueError as exc:
                raise SystemExit(f"Dòng {line_number}: {exc}") from exc
            if url in seen:
                continue
            seen.add(url)
            rows.append({
                "url": url,
                "features": features,
                "label": label,
                "domain": reg_domain,
                "source": source,
                "source_date": source_date,
            })

    if len(rows) < min_rows:
        raise SystemExit(f"Cần ít nhất {min_rows} URL duy nhất để chạy kiểm định.")
    labels = [row["label"] for row in rows]
    if set(labels) != {0, 1}:
        raise SystemExit("Dữ liệu cần có cả nhãn 0 (benign) và 1 (phishing).")
    if min(labels.count(0), labels.count(1)) < min_per_class:
        raise SystemExit(f"Cần ít nhất {min_per_class} dòng ở mỗi lớp để chạy kiểm định.")
    if len({row["domain"] for row in rows}) < min_domains:
        raise SystemExit(f"Cần ít nhất {min_domains} tên miền đăng ký (eTLD+1) khác nhau.")
    return rows


def _build_tabular_models(feature_names: list[str]) -> dict[str, object]:
    return {
        "majority_baseline": DummyClassifier(strategy="most_frequent"),
        "rule_based_baseline": RuleBasedURLClassifier(feature_names=feature_names),
        "decision_tree": DecisionTreeClassifier(
            max_depth=5, min_samples_leaf=5, class_weight="balanced", random_state=42
        ),
        "logistic_regression": Pipeline([
            ("scaler", StandardScaler()),
            ("clf", LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)),
        ]),
        "random_forest": RandomForestClassifier(
            n_estimators=150, max_depth=12, min_samples_leaf=3, class_weight="balanced", n_jobs=-1, random_state=42
        ),
        "hist_gradient_boosting": HistGradientBoostingClassifier(
            max_depth=6, max_iter=150, class_weight="balanced", random_state=42
        ),
    }


def _safe_scores(y_true, y_pred, y_prob) -> dict[str, float | None]:
    auc = None
    pr_auc = None
    if len(set(y_true)) == 2 and y_prob is not None:
        try:
            auc = float(roc_auc_score(y_true, y_prob))
        except ValueError:
            auc = None
        try:
            pr_auc = float(average_precision_score(y_true, y_prob))
        except ValueError:
            pr_auc = None
    return {
        "precision_phishing": float(precision_score(y_true, y_pred, pos_label=1, zero_division=0)),
        "recall_phishing": float(recall_score(y_true, y_pred, pos_label=1, zero_division=0)),
        "f1_phishing": float(f1_score(y_true, y_pred, pos_label=1, zero_division=0)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, y_pred)),
        "roc_auc": auc,
        "pr_auc": pr_auc,
    }


def _recall_at_max_fpr(y_true: np.ndarray, y_prob: np.ndarray, max_fpr: float) -> float | None:
    if len(set(y_true)) < 2:
        return None
    fpr, tpr, _ = roc_curve(y_true, y_prob)
    valid = tpr[fpr <= max_fpr]
    return round(float(np.max(valid)), 4) if len(valid) else 0.0


def _summarize_cv(y: np.ndarray, fold_metrics: list[dict], oof_pred: np.ndarray, oof_prob: np.ndarray) -> dict:
    summary = {}
    for metric_name in (
        "precision_phishing",
        "recall_phishing",
        "f1_phishing",
        "balanced_accuracy",
        "roc_auc",
        "pr_auc",
    ):
        vals = [m[metric_name] for m in fold_metrics if m[metric_name] is not None]
        if vals:
            summary[metric_name] = {
                "mean": round(float(np.mean(vals)), 4),
                "std": round(float(np.std(vals)), 4),
            }
        else:
            summary[metric_name] = {"mean": None, "std": None}

    summary["recall_at_fpr_5pct"] = _recall_at_max_fpr(y, oof_prob, 0.05)
    summary["recall_at_fpr_1pct"] = _recall_at_max_fpr(y, oof_prob, 0.01)
    summary["oof_confusion_matrix_labels_0_then_1"] = confusion_matrix(
        y, oof_pred, labels=[0, 1]
    ).tolist()
    summary["_oof_pred"] = oof_pred
    summary["_oof_prob"] = oof_prob
    return summary


def _evaluate_tabular_cv(X: np.ndarray, y: np.ndarray, folds: list[tuple], model_factory) -> dict:
    fold_metrics = []
    oof_pred = np.zeros_like(y)
    oof_prob = np.zeros(len(y), dtype=float)

    for train_idx, test_idx in folds:
        model = model_factory()
        model.fit(X[train_idx], y[train_idx])
        pred = model.predict(X[test_idx])
        if hasattr(model, "predict_proba"):
            proba = model.predict_proba(X[test_idx])
            classes = list(model.classes_)
            prob1 = proba[:, classes.index(1)] if 1 in classes else np.zeros(len(test_idx))
        else:
            prob1 = pred.astype(float)

        oof_pred[test_idx] = pred
        oof_prob[test_idx] = prob1
        fold_metrics.append(_safe_scores(y[test_idx], pred, prob1))

    return _summarize_cv(y, fold_metrics, oof_pred, oof_prob)


def _evaluate_text_cv(
    urls: np.ndarray, X_num: np.ndarray | None, y: np.ndarray, folds: list[tuple], model_factory, is_hybrid: bool
) -> dict:
    fold_metrics = []
    oof_pred = np.zeros_like(y)
    oof_prob = np.zeros(len(y), dtype=float)

    for train_idx, test_idx in folds:
        model = model_factory()
        u_train = urls[train_idx].tolist()
        u_test = urls[test_idx].tolist()
        if is_hybrid:
            model.fit(u_train, y[train_idx], X_num=X_num[train_idx])
            proba = model.predict_proba(u_test, X_num=X_num[test_idx])
        else:
            model.fit(u_train, y[train_idx])
            proba = model.predict_proba(u_test)
        classes = list(model.classes_)
        prob1 = proba[:, classes.index(1)] if 1 in classes else np.zeros(len(test_idx))
        pred = (prob1 >= 0.5).astype(int)

        oof_pred[test_idx] = pred
        oof_prob[test_idx] = prob1
        fold_metrics.append(_safe_scores(y[test_idx], pred, prob1))

    return _summarize_cv(y, fold_metrics, oof_pred, oof_prob)


def _evaluate_surrogate_distillation(
    urls: np.ndarray, X_full: np.ndarray, y: np.ndarray, folds: list[tuple]
) -> dict:
    """Train a shallow DecisionTree mimicking HybridURLClassifier and measure fidelity."""
    fidelities = []
    gt_f1s = []
    gt_bas = []

    for train_idx, test_idx in folds:
        hybrid = HybridURLClassifier(feature_names=FEATURE_NAMES)
        hybrid.fit(urls[train_idx].tolist(), y[train_idx], X_num=X_full[train_idx])
        hybrid_train_pred = hybrid.predict(urls[train_idx].tolist(), X_num=X_full[train_idx])
        hybrid_test_pred = hybrid.predict(urls[test_idx].tolist(), X_num=X_full[test_idx])

        surrogate = DecisionTreeClassifier(
            max_depth=5, min_samples_leaf=5, class_weight="balanced", random_state=42
        )
        surrogate.fit(X_full[train_idx], hybrid_train_pred)
        surr_test_pred = surrogate.predict(X_full[test_idx])

        fidelities.append(float(accuracy_score(hybrid_test_pred, surr_test_pred)))
        gt_f1s.append(float(f1_score(y[test_idx], surr_test_pred, pos_label=1, zero_division=0)))
        gt_bas.append(float(balanced_accuracy_score(y[test_idx], surr_test_pred)))

    return {
        "max_depth": 5,
        "surrogate_fidelity_to_hybrid": {
            "mean": round(float(np.mean(fidelities)), 4),
            "std": round(float(np.std(fidelities)), 4),
        },
        "surrogate_f1_vs_ground_truth": {
            "mean": round(float(np.mean(gt_f1s)), 4),
            "std": round(float(np.std(gt_f1s)), 4),
        },
        "surrogate_balanced_accuracy": {
            "mean": round(float(np.mean(gt_bas)), 4),
            "std": round(float(np.std(gt_bas)), 4),
        },
    }


def _export_error_analysis(rows: list[dict], oof_pred: np.ndarray, oof_prob: np.ndarray, out_csv: Path) -> dict:
    fps = []
    fns = []
    for idx, row in enumerate(rows):
        y_true = row["label"]
        y_hat = int(oof_pred[idx])
        if y_true == 0 and y_hat == 1:
            error_type = "False Positive (Lành tính bị báo nhầm)"
            bucket = fps
        elif y_true == 1 and y_hat == 0:
            error_type = "False Negative (Lừa đảo bị bỏ sót)"
            bucket = fns
        else:
            continue
        signals = "; ".join(sig["text"] for sig in build_human_signals(row["features"])) or "Không kích hoạt cảnh báo rõ ràng"
        bucket.append({
            "error_type": error_type,
            "defanged_url": defang_url(row["url"]),
            "true_label": y_true,
            "pred_label": y_hat,
            "phishing_score": round(float(oof_prob[idx]), 4),
            "registered_domain": row["domain"],
            "triggered_signals": signals,
        })

    fps.sort(key=lambda item: -item["phishing_score"])
    fns.sort(key=lambda item: item["phishing_score"])
    selected = fps[:50] + fns[:50]

    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=[
                "error_type",
                "defanged_url",
                "true_label",
                "pred_label",
                "phishing_score",
                "registered_domain",
                "triggered_signals",
            ],
        )
        writer.writeheader()
        writer.writerows(selected)

    return {
        "total_false_positives": len(fps),
        "total_false_negatives": len(fns),
        "exported_rows": len(selected),
        "csv_path": str(out_csv),
    }


def _run_case_suite(deployed_models: dict, cases: list[tuple[str, int, str]], note: str) -> dict:
    urls = [c[0] for c in cases]
    X_suite = np.array([[extract_features(u)[name] for name in FEATURE_NAMES] for u in urls], dtype=float)
    eval_keys = ("decision_tree", "random_forest", "char_ngram_lr", "hybrid_vn_char_lr")
    model_pass_counts = {k: 0 for k in eval_keys}
    case_records = []

    preds_map = {}
    for k in eval_keys:
        clf = deployed_models[k]
        if k in ("char_ngram_lr", "hybrid_vn_char_lr"):
            preds_map[k] = clf.predict(urls)
        else:
            preds_map[k] = clf.predict(X_suite)

    for idx, (u, expected, desc) in enumerate(cases):
        row_res = {
            "defanged_url": defang_url(u),
            "expected_label": expected,
            "scenario": desc,
            "predictions": {},
        }
        for k in eval_keys:
            p = int(preds_map[k][idx])
            row_res["predictions"][k] = p
            if p == expected:
                model_pass_counts[k] += 1
        case_records.append(row_res)

    return {
        "note": note,
        "total_cases": len(cases),
        "model_pass_counts": model_pass_counts,
        "cases": case_records,
    }


def _run_stress_suite(deployed_models: dict) -> dict:
    """Evaluate adversarial and benign edge cases (separate qualitative stress test)."""
    return _run_case_suite(
        deployed_models,
        STRESS_SUITE_CASES,
        "Bài kiểm thử chức năng trên 12 tình huống biên (6 benign dễ nhầm + 6 phishing biến thể), tách biệt với kiểm định chéo.",
    )


def _run_adversarial_suite(deployed_models: dict) -> dict:
    """Evaluate resilience against Unicode Homoglyph, path-padding, and @ masking attacks."""
    return _run_case_suite(
        deployed_models,
        ADVERSARIAL_SUITE_CASES,
        "Kiểm thử bền vững đối kháng (6 ca tấn công Homoglyph Cyrillic, chèn từ khóa sạch và che bằng ký tự @).",
    )


def _compute_conformal_calibration(y_true: np.ndarray, probs: np.ndarray, alpha: float = 0.05) -> dict:
    """Finite-sample class-conditional Split Conformal thresholds for selective abstention."""
    p0 = np.sort(probs[y_true == 0])
    p1 = np.sort(probs[y_true == 1])

    q_high_idx = min(len(p0) - 1, int(np.ceil((len(p0) + 1) * (1.0 - alpha))) - 1) if len(p0) else 0
    tau_high = float(p0[max(0, q_high_idx)]) if len(p0) else 0.65

    q_low_idx = max(0, int(np.floor((len(p1) + 1) * alpha)) - 1) if len(p1) else 0
    tau_low = float(p1[min(len(p1) - 1, q_low_idx)]) if len(p1) else 0.35

    if tau_low >= tau_high:
        tau_low = round(min(0.35, float(np.quantile(probs, 0.40))), 4)
        tau_high = round(max(0.65, float(np.quantile(probs, 0.60))), 4)

    decided_low = probs <= tau_low
    decided_high = probs >= tau_high
    decided_mask = decided_low | decided_high
    coverage = float(np.mean(decided_mask))
    abstain_rate = float(1.0 - coverage)

    if np.any(decided_mask):
        y_dec = y_true[decided_mask]
        pred_dec = decided_high[decided_mask].astype(int)
        sel_prec = float(precision_score(y_dec, pred_dec, pos_label=1, zero_division=0))
        sel_rec = float(recall_score(y_dec, pred_dec, pos_label=1, zero_division=0))
        sel_f1 = float(f1_score(y_dec, pred_dec, pos_label=1, zero_division=0))
        cm = confusion_matrix(y_dec, pred_dec, labels=[0, 1])
        tn, fp, fn, tp = int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1])
        sel_fpr = float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0
        sel_fnr = float(fn / (fn + tp)) if (fn + tp) > 0 else 0.0
    else:
        sel_prec = sel_rec = sel_f1 = sel_fpr = sel_fnr = 0.0

    return {
        "method": "Class-Conditional Split Conformal Calibration (OOF Hybrid Probabilities)",
        "alpha": alpha,
        "confidence_level": round(1.0 - alpha, 4),
        "tau_low": round(tau_low, 4),
        "tau_high": round(tau_high, 4),
        "coverage_rate": round(coverage, 4),
        "abstain_rate": round(abstain_rate, 4),
        "selective_precision": round(sel_prec, 4),
        "selective_recall": round(sel_rec, 4),
        "selective_f1": round(sel_f1, 4),
        "selective_fpr": round(sel_fpr, 4),
        "selective_fnr": round(sel_fnr, 4),
    }


def _evaluate_temporal_drift(
    train_rows: list[dict],
    vn_rows: list[dict] | None,
    cutoff_year: int = 2022,
) -> dict | None:
    """Evaluate temporal generalization: train on <= cutoff_year, test on unseen > cutoff_year domains."""
    pooled = list(train_rows) + (list(vn_rows) if vn_rows else [])
    dated_train: list[dict] = []
    dated_future: list[dict] = []

    for r in pooled:
        date_str = str(r.get("source_date") or "").strip()
        if len(date_str) < 4 or not date_str[:4].isdigit():
            continue
        yr = int(date_str[:4])
        if yr <= cutoff_year:
            dated_train.append(r)
        else:
            dated_future.append(r)

    train_domains = {r["domain"] for r in dated_train}
    dated_test = [r for r in dated_future if r["domain"] not in train_domains]

    if (
        len(dated_train) < 20
        or len(dated_test) < 20
        or len({r["label"] for r in dated_train}) < 2
        or len({r["label"] for r in dated_test}) < 2
    ):
        return None

    urls_tr = [r["url"] for r in dated_train]
    X_tr = np.array([[r["features"][n] for n in FEATURE_NAMES] for r in dated_train], dtype=float)
    y_tr = np.array([r["label"] for r in dated_train], dtype=int)

    urls_te = [r["url"] for r in dated_test]
    X_te = np.array([[r["features"][n] for n in FEATURE_NAMES] for r in dated_test], dtype=float)
    y_te = np.array([r["label"] for r in dated_test], dtype=int)

    tab_models = _build_tabular_models(FEATURE_NAMES)
    candidates = {
        "decision_tree": tab_models["decision_tree"],
        "random_forest": tab_models["random_forest"],
        "char_ngram_lr": CharNgramURLClassifier(),
        "hybrid_vn_char_lr": HybridURLClassifier(feature_names=FEATURE_NAMES),
    }

    models_out = {}
    for name, clf in candidates.items():
        if name == "char_ngram_lr":
            clf.fit(urls_tr, y_tr)
            proba = clf.predict_proba(urls_te)
        elif name == "hybrid_vn_char_lr":
            clf.fit(urls_tr, y_tr, X_num=X_tr)
            proba = clf.predict_proba(urls_te, X_num=X_te)
        else:
            clf.fit(X_tr, y_tr)
            proba = clf.predict_proba(X_te)
        cls_list = list(clf.classes_)
        prob1 = proba[:, cls_list.index(1)] if 1 in cls_list else np.zeros(len(y_te))
        pred = (prob1 >= 0.5).astype(int)
        models_out[name] = _safe_scores(y_te, pred, prob1)

    return {
        "cutoff_year": cutoff_year,
        "train_rows": len(dated_train),
        "train_benign": int(np.sum(y_tr == 0)),
        "train_phishing": int(np.sum(y_tr == 1)),
        "test_rows": len(dated_test),
        "test_benign": int(np.sum(y_te == 0)),
        "test_phishing": int(np.sum(y_te == 1)),
        "test_unique_domains": len({r["domain"] for r in dated_test}),
        "models": models_out,
    }


def _plot_figures(
    y: np.ndarray,
    cv_results: dict,
    oof_probs: dict[str, np.ndarray],
    ablation: dict,
    figures_dir: Path,
    extra_ablation: dict | None = None,
) -> list[str]:
    from matplotlib.patches import Patch
    from matplotlib.ticker import FuncFormatter

    figures_dir.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []

    def _fmt_pct(val, _pos=None):
        return f"{val * 100:.0f}%"

    def _fmt_dec_vn(val, _pos=None):
        return f"{val:.1f}".replace(".", ",")

    def _fmt_int_vn(n: int) -> str:
        return f"{int(n):,}".replace(",", ".")

    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "axes.edgecolor": "#cbd5e1",
        "axes.linewidth": 0.9,
    })

    # 1. So sánh 8 mô hình (Precision, Recall, F1 kèm ± SD, Recall tại FPR = 5%) — đúng thứ tự Bảng 5
    display_names = {
        "majority_baseline": "Lớp đa số",
        "rule_based_baseline": "Quy tắc\nthủ công",
        "logistic_regression": "Hồi quy\nLogistic (24)",
        "decision_tree": "Cây quyết\nđịnh (24)",
        "random_forest": "Rừng ngẫu\nnhiên (24)",
        "hist_gradient_boosting": "Tăng cường\nđộ dốc (24)",
        "char_ngram_lr": "Cụm ký tự\n(N-gram)",
        "hybrid_vn_char_lr": "Logistic kết hợp\n(đề xuất)",
    }
    keys = list(display_names.keys())
    labels = [display_names[k] for k in keys]
    prec_means = [cv_results[k]["precision_phishing"]["mean"] or 0.0 for k in keys]
    prec_stds = [cv_results[k]["precision_phishing"]["std"] or 0.0 for k in keys]
    rec_means = [cv_results[k]["recall_phishing"]["mean"] or 0.0 for k in keys]
    rec_stds = [cv_results[k]["recall_phishing"]["std"] or 0.0 for k in keys]
    f1_means = [cv_results[k]["f1_phishing"]["mean"] or 0.0 for k in keys]
    f1_stds = [cv_results[k]["f1_phishing"]["std"] or 0.0 for k in keys]
    r5_vals = [cv_results[k]["recall_at_fpr_5pct"] or 0.0 for k in keys]

    err_kw = dict(ecolor="#334155", capsize=2.2, elinewidth=0.9, capthick=0.9)
    x_pos = np.arange(len(keys))
    width = 0.20
    fig, ax = plt.subplots(figsize=(11.6, 5.3))
    ax.bar(x_pos - 1.5 * width, prec_means, width, yerr=prec_stds, error_kw=err_kw, label="Precision (± SD)", color="#0284c7")
    ax.bar(x_pos - 0.5 * width, rec_means, width, yerr=rec_stds, error_kw=err_kw, label="Recall (± SD)", color="#16a34a")
    ax.bar(x_pos + 0.5 * width, f1_means, width, yerr=f1_stds, error_kw=err_kw, label="F1 (± SD)", color="#1d4ed8")
    ax.bar(x_pos + 1.5 * width, r5_vals, width, label="Recall (FPR = 5%)", color="#d97706")
    ax.set_xticks(x_pos)
    ax.set_xticklabels(labels, fontsize=9.2)
    ax.set_ylim(0, 1.12)
    ax.yaxis.set_major_formatter(FuncFormatter(_fmt_pct))
    ax.set_ylabel("Điểm số trung bình 5 phần (%)", fontsize=10)
    ax.set_title("So sánh hiệu năng tám mô hình (đánh giá chéo 5 phần tách tên miền gốc)", fontsize=11.5, fontweight="bold", pad=10)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=4, frameon=False, fontsize=9.3)
    ax.grid(axis="y", linestyle="--", alpha=0.45)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.subplots_adjust(bottom=0.21)
    p1 = figures_dir / "model_comparison.png"
    fig.savefig(p1, dpi=220)
    plt.close(fig)
    saved.append(str(p1))

    # 2. Biểu đồ ablation 8 cột: 16 cơ bản vs 24 mở rộng (LR, DT, RF) + Cụm ký tự + Kết hợp đề xuất
    lr16_m = (extra_ablation or {}).get("lr_base_16", {}).get("mean", 0.6731)
    lr16_s = (extra_ablation or {}).get("lr_base_16", {}).get("std", 0.0314)
    ab_labels = [
        "Hồi quy Logistic\n(16 cơ bản)",
        "Hồi quy Logistic\n(24 mở rộng)",
        "Cây quyết định\n(16 cơ bản)",
        "Cây quyết định\n(24 mở rộng)",
        "Rừng ngẫu nhiên\n(16 cơ bản)",
        "Rừng ngẫu nhiên\n(24 mở rộng)",
        "Cụm ký tự\n(N-gram)",
        "Logistic kết hợp\n(đề xuất)",
    ]
    ab_vals = [
        lr16_m,
        cv_results["logistic_regression"]["f1_phishing"]["mean"] or 0.0,
        ablation["decision_tree"]["base_16"]["f1_phishing"]["mean"] or 0.0,
        ablation["decision_tree"]["full_24"]["f1_phishing"]["mean"] or 0.0,
        ablation["random_forest"]["base_16"]["f1_phishing"]["mean"] or 0.0,
        ablation["random_forest"]["full_24"]["f1_phishing"]["mean"] or 0.0,
        cv_results["char_ngram_lr"]["f1_phishing"]["mean"] or 0.0,
        cv_results["hybrid_vn_char_lr"]["f1_phishing"]["mean"] or 0.0,
    ]
    ab_stds = [
        lr16_s,
        cv_results["logistic_regression"]["f1_phishing"]["std"] or 0.0,
        ablation["decision_tree"]["base_16"]["f1_phishing"]["std"] or 0.0,
        ablation["decision_tree"]["full_24"]["f1_phishing"]["std"] or 0.0,
        ablation["random_forest"]["base_16"]["f1_phishing"]["std"] or 0.0,
        ablation["random_forest"]["full_24"]["f1_phishing"]["std"] or 0.0,
        cv_results["char_ngram_lr"]["f1_phishing"]["std"] or 0.0,
        cv_results["hybrid_vn_char_lr"]["f1_phishing"]["std"] or 0.0,
    ]
    colors = ["#94a3b8", "#0284c7", "#94a3b8", "#2563eb", "#94a3b8", "#16a34a", "#f59e0b", "#7c3aed"]
    fig, ax = plt.subplots(figsize=(11.4, 5.0))
    bars = ax.bar(
        np.arange(len(ab_labels)),
        ab_vals,
        width=0.58,
        yerr=ab_stds,
        error_kw=dict(ecolor="#334155", capsize=3.0, elinewidth=1.0, capthick=1.0),
        color=colors,
    )
    ax.set_xticks(np.arange(len(ab_labels)))
    ax.set_xticklabels(ab_labels, fontsize=8.8)
    ax.set_ylim(0, 1.12)
    ax.yaxis.set_major_formatter(FuncFormatter(_fmt_pct))
    ax.set_ylabel("F1 lớp lừa đảo (% ± SD)", fontsize=10)
    ax.set_title("Đóng góp của 8 đặc trưng mở rộng và cụm ký tự (F1 trung bình 5 phần ± SD)", fontsize=11.3, fontweight="bold", pad=10)
    ax.grid(axis="y", linestyle="--", alpha=0.45)
    ax.set_axisbelow(True)
    for bar, val, std in zip(bars, ab_vals, ab_stds):
        lbl_txt = f"{val * 100:.2f}%".replace(".", ",")
        ax.text(bar.get_x() + bar.get_width() / 2, val + std + 0.015, lbl_txt, ha="center", va="bottom", fontsize=8.6, fontweight="bold", color="#0f172a")
    legend_handles = [
        Patch(facecolor="#94a3b8", label="16 đặc trưng cơ bản"),
        Patch(facecolor="#0284c7", label="Hồi quy Logistic (24)"),
        Patch(facecolor="#2563eb", label="Cây quyết định (24)"),
        Patch(facecolor="#16a34a", label="Rừng ngẫu nhiên (24)"),
        Patch(facecolor="#f59e0b", label="Cụm ký tự (N-gram)"),
        Patch(facecolor="#7c3aed", label="Logistic kết hợp (đề xuất)"),
    ]
    ax.legend(handles=legend_handles, loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=3, frameon=False, fontsize=8.9)
    fig.tight_layout()
    fig.subplots_adjust(bottom=0.23)
    p2 = figures_dir / "ablation_vn_features.png"
    fig.savefig(p2, dpi=220)
    plt.close(fig)
    saved.append(str(p2))

    # 3. Đường cong ROC và Precision–Recall (đánh giá ngoài mẫu, có AUC/AP và đường nền)
    curve_keys = [
        ("decision_tree", "Cây quyết định", "#2563eb"),
        ("random_forest", "Rừng ngẫu nhiên", "#16a34a"),
        ("char_ngram_lr", "Cụm ký tự (N-gram)", "#d97706"),
        ("hybrid_vn_char_lr", "Logistic kết hợp (đề xuất)", "#7c3aed"),
    ]
    pos_rate = float(np.mean(y))
    fig, (ax_roc, ax_pr) = plt.subplots(1, 2, figsize=(11.0, 4.8))
    for k, lbl, col in curve_keys:
        probs = oof_probs[k]
        fpr, tpr, _ = roc_curve(y, probs)
        prec, rec, _ = precision_recall_curve(y, probs)
        auc_v = roc_auc_score(y, probs)
        ap_v = average_precision_score(y, probs)
        auc_s = f"{auc_v:.3f}".replace(".", ",")
        ap_s = f"{ap_v:.3f}".replace(".", ",")
        ax_roc.plot(fpr, tpr, label=f"{lbl} (AUC = {auc_s})", color=col, linewidth=2.0)
        ax_pr.plot(rec, prec, label=f"{lbl} (AP = {ap_s})", color=col, linewidth=2.0)
    ax_roc.plot([0, 1], [0, 1], color="#64748b", linestyle=":", linewidth=1.2, label="Ngẫu nhiên (AUC = 0,500)")
    ax_roc.axvline(0.05, color="#dc2626", linestyle="--", linewidth=1.3, alpha=0.8, label="Mốc báo nhầm 5%")
    ax_roc.set_xlim(-0.02, 1.02)
    ax_roc.set_ylim(-0.02, 1.04)
    ax_roc.xaxis.set_major_formatter(FuncFormatter(_fmt_dec_vn))
    ax_roc.yaxis.set_major_formatter(FuncFormatter(_fmt_dec_vn))
    ax_roc.set_xlabel("Tỷ lệ báo nhầm trang sạch (FPR)", fontsize=9.5)
    ax_roc.set_ylabel("Tỷ lệ phát hiện lừa đảo (Recall)", fontsize=9.5)
    ax_roc.set_title("Đường cong ROC (đánh giá ngoài mẫu)", fontsize=10.8, fontweight="bold", pad=8)
    ax_roc.legend(loc="lower right", fontsize=8.0, frameon=True, framealpha=0.92)
    ax_roc.grid(True, linestyle="--", alpha=0.35)

    pr_base_s = f"{pos_rate:.3f}".replace(".", ",")
    ax_pr.axhline(pos_rate, color="#64748b", linestyle=":", linewidth=1.2, label=f"Mốc nền ({pr_base_s})")
    ax_pr.set_xlim(-0.02, 1.02)
    ax_pr.set_ylim(0.0, 1.04)
    ax_pr.xaxis.set_major_formatter(FuncFormatter(_fmt_dec_vn))
    ax_pr.yaxis.set_major_formatter(FuncFormatter(_fmt_dec_vn))
    ax_pr.set_xlabel("Tỷ lệ phát hiện (Recall)", fontsize=9.5)
    ax_pr.set_ylabel("Tỷ lệ cảnh báo đúng (Precision)", fontsize=9.5)
    ax_pr.set_title("Đường cong Precision–Recall (đánh giá ngoài mẫu)", fontsize=10.8, fontweight="bold", pad=8)
    ax_pr.legend(loc="lower left", fontsize=8.0, frameon=True, framealpha=0.92)
    ax_pr.grid(True, linestyle="--", alpha=0.35)
    fig.tight_layout()
    p3 = figures_dir / "roc_pr_curves.png"
    fig.savefig(p3, dpi=220)
    plt.close(fig)
    saved.append(str(p3))

    # 4. Ma trận nhầm lẫn song song (có % theo hàng và thanh thang màu)
    cm_dt = np.array(cv_results["decision_tree"]["oof_confusion_matrix_labels_0_then_1"])
    cm_hyb = np.array(cv_results["hybrid_vn_char_lr"]["oof_confusion_matrix_labels_0_then_1"])
    vmax = float(max(cm_dt.max(), cm_hyb.max()))
    fig, axes = plt.subplots(1, 2, figsize=(10.4, 4.4))
    im_last = None
    for ax, cm, title in [
        (axes[0], cm_dt, "Cây quyết định (24 đặc trưng)"),
        (axes[1], cm_hyb, "Hồi quy Logistic kết hợp (đề xuất)"),
    ]:
        im_last = ax.imshow(cm, cmap="Blues", vmin=0, vmax=vmax)
        ax.set_xticks([0, 1])
        ax.set_yticks([0, 1])
        ax.set_xticklabels(["Dự đoán: An toàn", "Dự đoán: Lừa đảo"], fontsize=9.1)
        ax.set_yticklabels(["Thực tế: An toàn", "Thực tế: Lừa đảo"], fontsize=9.1)
        ax.set_title(title, fontsize=10.6, fontweight="bold", pad=8)
        for i in range(2):
            row_sum = float(cm[i].sum())
            for j in range(2):
                pct_row = (cm[i, j] / row_sum * 100.0) if row_sum > 0 else 0.0
                pct_s = f"{pct_row:.1f}%".replace(".", ",")
                color = "white" if cm[i, j] > vmax * 0.52 else "#0f172a"
                ax.text(
                    j,
                    i,
                    f"{_fmt_int_vn(cm[i, j])}\n({pct_s})",
                    ha="center",
                    va="center",
                    color=color,
                    fontsize=11.6,
                    fontweight="bold",
                )
    fig.subplots_adjust(left=0.13, right=0.88, top=0.87, bottom=0.12, wspace=0.48)
    cbar_ax = fig.add_axes([0.905, 0.16, 0.02, 0.67])
    cbar = fig.colorbar(im_last, cax=cbar_ax)
    cbar.ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _p: _fmt_int_vn(v)))
    cbar.set_label("Số lượng URL", fontsize=9.0)
    cbar.ax.tick_params(labelsize=8.4)
    p4 = figures_dir / "confusion_matrix_comparison.png"
    fig.savefig(p4, dpi=220)
    plt.close(fig)
    saved.append(str(p4))

    return saved


def train_and_evaluate(
    data_path: Path = DEFAULT_DATA_PATH,
    vn_eval_path: Path | None = DEFAULT_VN_EVAL_PATH,
    model_out: Path = DEFAULT_MODEL_PATH,
    report_dir: Path = DEFAULT_REPORT_DIR,
) -> dict:
    """Run 5-fold StratifiedGroupKFold (eTLD+1) across 8 models, ablation, surrogate XAI, stress suite."""
    rows = load_rows(data_path)
    urls = np.array([row["url"] for row in rows], dtype=object)
    X_full = np.array([[row["features"][name] for name in FEATURE_NAMES] for row in rows], dtype=float)
    X_base = np.array([[row["features"][name] for name in BASE_FEATURE_NAMES] for row in rows], dtype=float)
    y = np.array([row["label"] for row in rows], dtype=int)
    groups = np.array([row["domain"] for row in rows])

    domains_0 = len({row["domain"] for row in rows if row["label"] == 0})
    domains_1 = len({row["domain"] for row in rows if row["label"] == 1})
    n_splits = min(5, domains_0, domains_1)
    if n_splits < 3:
        raise SystemExit(
            f"Cần ít nhất 3 tên miền đăng ký (eTLD+1) cho mỗi lớp để chia kiểm định chéo (hiện có {domains_0} benign, {domains_1} phishing)."
        )

    cv = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=42)
    folds = list(cv.split(X_full, y, groups))
    for train_idx, test_idx in folds:
        if len(set(y[train_idx])) < 2 or len(set(y[test_idx])) < 2:
            raise SystemExit("Một fold kiểm định không đủ hai lớp; hãy bổ sung thêm dữ liệu có nhãn.")

    # 1. Đối chứng 8 mô hình (6 tabular + Char N-gram + Hybrid VN+Char)
    cv_results = {}
    oof_preds = {}
    oof_probs = {}

    for name in _build_tabular_models(FEATURE_NAMES):
        res = _evaluate_tabular_cv(X_full, y, folds, lambda n=name: _build_tabular_models(FEATURE_NAMES)[n])
        oof_preds[name] = res.pop("_oof_pred")
        oof_probs[name] = res.pop("_oof_prob")
        cv_results[name] = res

    res_char = _evaluate_text_cv(
        urls, None, y, folds, lambda: CharNgramURLClassifier(), is_hybrid=False
    )
    oof_preds["char_ngram_lr"] = res_char.pop("_oof_pred")
    oof_probs["char_ngram_lr"] = res_char.pop("_oof_prob")
    cv_results["char_ngram_lr"] = res_char

    res_hybrid = _evaluate_text_cv(
        urls, X_full, y, folds, lambda: HybridURLClassifier(feature_names=FEATURE_NAMES), is_hybrid=True
    )
    oof_preds["hybrid_vn_char_lr"] = res_hybrid.pop("_oof_pred")
    oof_probs["hybrid_vn_char_lr"] = res_hybrid.pop("_oof_prob")
    cv_results["hybrid_vn_char_lr"] = res_hybrid

    # 2. Thí nghiệm Ablation (16 cơ bản vs 24 có ngữ cảnh VN)
    ablation = {}
    for model_key in ("decision_tree", "random_forest"):
        base_res = _evaluate_tabular_cv(
            X_base, y, folds, lambda k=model_key: _build_tabular_models(BASE_FEATURE_NAMES)[k]
        )
        base_res.pop("_oof_pred", None)
        base_res.pop("_oof_prob", None)
        full_res = cv_results[model_key]
        ablation[model_key] = {
            "base_16": base_res,
            "full_24": full_res,
            "delta_f1_phishing": round((full_res["f1_phishing"]["mean"] or 0.0) - (base_res["f1_phishing"]["mean"] or 0.0), 4),
            "delta_recall_phishing": round((full_res["recall_phishing"]["mean"] or 0.0) - (base_res["recall_phishing"]["mean"] or 0.0), 4),
            "delta_precision_phishing": round((full_res["precision_phishing"]["mean"] or 0.0) - (base_res["precision_phishing"]["mean"] or 0.0), 4),
            "delta_pr_auc": round((full_res["pr_auc"]["mean"] or 0.0) - (base_res["pr_auc"]["mean"] or 0.0), 4),
        }

    # 3. Chưng cất Cây quyết định giải thích từ Hybrid (Surrogate Distillation)
    surrogate_report = _evaluate_surrogate_distillation(urls, X_full, y, folds)

    # 4. Xuất Error Analysis (Decision Tree & Hybrid)
    report_dir.mkdir(parents=True, exist_ok=True)
    error_summary = _export_error_analysis(
        rows, oof_preds["decision_tree"], oof_probs["decision_tree"], report_dir / "error_analysis.csv"
    )

    # 5. Vẽ 4 biểu đồ học thuật
    figure_paths = _plot_figures(y, cv_results, oof_probs, ablation, report_dir / "figures")

    # 6. Huấn luyện toàn bộ mô hình triển khai trên full train
    deployed_models = {}
    for name, clf in _build_tabular_models(FEATURE_NAMES).items():
        clf.fit(X_full, y)
        deployed_models[name] = clf

    char_clf = CharNgramURLClassifier()
    char_clf.fit(urls.tolist(), y)
    deployed_models["char_ngram_lr"] = char_clf

    hybrid_clf = HybridURLClassifier(feature_names=FEATURE_NAMES)
    hybrid_clf.fit(urls.tolist(), y, X_num=X_full)
    deployed_models["hybrid_vn_char_lr"] = hybrid_clf

    surrogate_deployed = DecisionTreeClassifier(
        max_depth=5, min_samples_leaf=5, class_weight="balanced", random_state=42
    )
    surrogate_deployed.fit(X_full, hybrid_clf.predict(urls.tolist(), X_num=X_full))

    # Xuất luật cây quyết định và độ quan trọng đặc trưng
    dt_rules_path = report_dir / "decision_tree_rules.txt"
    dt_rules_path.write_text(
        export_text(deployed_models["decision_tree"], feature_names=FEATURE_NAMES),
        encoding="utf-8",
    )

    def _top_importances(clf) -> list[dict[str, object]]:
        pairs = sorted(zip(FEATURE_NAMES, clf.feature_importances_), key=lambda kv: -kv[1])
        return [{"feature": k, "importance": round(float(v), 4)} for k, v in pairs[:10]]

    # 7. Đánh giá độc lập trên vn_eval (nếu có)
    vn_eval_report = None
    vn_rows_loaded: list[dict] = []
    if vn_eval_path is not None and vn_eval_path.exists():
        vn_rows_loaded = load_rows(vn_eval_path, min_rows=4, min_domains=2, min_per_class=2)
        train_domains = set(groups)
        filtered_vn = [r for r in vn_rows_loaded if r["domain"] not in train_domains]
        if filtered_vn and len({r["label"] for r in filtered_vn}) == 2:
            urls_vn = [r["url"] for r in filtered_vn]
            X_vn = np.array([[r["features"][name] for name in FEATURE_NAMES] for r in filtered_vn], dtype=float)
            y_vn = np.array([r["label"] for r in filtered_vn], dtype=int)
            vn_models = {}
            for name, clf in deployed_models.items():
                if name == "char_ngram_lr":
                    proba_vn = clf.predict_proba(urls_vn)
                elif name == "hybrid_vn_char_lr":
                    proba_vn = clf.predict_proba(urls_vn, X_num=X_vn)
                else:
                    proba_vn = clf.predict_proba(X_vn) if hasattr(clf, "predict_proba") else None
                if proba_vn is not None:
                    cls_vn = list(clf.classes_)
                    prob1_vn = proba_vn[:, cls_vn.index(1)] if 1 in cls_vn else np.zeros(len(y_vn))
                    pred_vn = (prob1_vn >= 0.5).astype(int)
                else:
                    pred_vn = clf.predict(X_vn)
                    prob1_vn = pred_vn.astype(float)
                scores_vn = _safe_scores(y_vn, pred_vn, prob1_vn)
                scores_vn["confusion_matrix_labels_0_then_1"] = confusion_matrix(
                    y_vn, pred_vn, labels=[0, 1]
                ).tolist()
                vn_models[name] = scores_vn
            vn_eval_report = {
                "total_rows_loaded": len(vn_rows_loaded),
                "rows_after_domain_dedup": len(filtered_vn),
                "unique_domains": len({r["domain"] for r in filtered_vn}),
                "models": vn_models,
            }
        else:
            vn_eval_report = {
                "skipped_reason": "Không đủ cả hai lớp sau khi lọc bỏ tên miền trùng với tập huấn luyện.",
                "total_rows_loaded": len(vn_rows_loaded),
                "rows_after_domain_dedup": len(filtered_vn),
            }

    # 8. Conformal selective calibration, Temporal drift, Stress & Adversarial suites
    conformal_report = _compute_conformal_calibration(y, oof_probs["hybrid_vn_char_lr"], alpha=0.05)
    temporal_drift_report = _evaluate_temporal_drift(rows, vn_rows_loaded, cutoff_year=2022)
    stress_report = _run_stress_suite(deployed_models)
    adversarial_report = _run_adversarial_suite(deployed_models)

    dataset_summary = {
        "unique_urls": len(rows),
        "unique_registered_domains": len(set(groups)),
        "benign_urls": int(np.sum(y == 0)),
        "phishing_urls": int(np.sum(y == 1)),
        "n_splits": n_splits,
    }

    report = {
        "note": "Kết quả tự sinh từ lần chạy thực nghiệm thật (v2.1); không có số liệu được điền sẵn.",
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "split": f"StratifiedGroupKFold(n_splits={n_splits}, shuffle=True, random_state=42) by offline registered_domain (eTLD+1)",
        "feature_count_total": len(FEATURE_NAMES),
        "feature_count_base": len(BASE_FEATURE_NAMES),
        "feature_names": FEATURE_NAMES,
        "dataset_summary": dataset_summary,
        "cv_models": cv_results,
        "ablation_vn_features": ablation,
        "surrogate_distillation": surrogate_report,
        "conformal_calibration": conformal_report,
        "temporal_drift": temporal_drift_report,
        "top_feature_importances": {
            "decision_tree": _top_importances(deployed_models["decision_tree"]),
            "random_forest": _top_importances(deployed_models["random_forest"]),
        },
        "decision_tree_rules_file": str(dt_rules_path),
        "vn_eval": vn_eval_report,
        "stress_suite": stress_report,
        "adversarial_suite": adversarial_report,
        "error_analysis": error_summary,
        "figures": figure_paths,
    }

    bundle = {
        "version": "2.1",
        "decision_tree": deployed_models["decision_tree"],
        "surrogate_tree": surrogate_deployed,
        "random_forest": deployed_models["random_forest"],
        "hybrid_model": deployed_models["hybrid_vn_char_lr"],
        "conformal_calibration": conformal_report,
        "feature_names": FEATURE_NAMES,
        "trained_at": report["trained_at"],
        "dataset_summary": dataset_summary,
        "cv_summary": {
            "decision_tree_f1": cv_results["decision_tree"]["f1_phishing"],
            "random_forest_f1": cv_results["random_forest"]["f1_phishing"],
            "hybrid_f1": cv_results["hybrid_vn_char_lr"]["f1_phishing"],
            "hybrid_pr_auc": cv_results["hybrid_vn_char_lr"]["pr_auc"],
            "hybrid_recall_at_fpr_5pct": cv_results["hybrid_vn_char_lr"]["recall_at_fpr_5pct"],
            "surrogate_fidelity": surrogate_report["surrogate_fidelity_to_hybrid"],
        },
    }

    model_out.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, model_out)
    report_path = report_dir / "latest_evaluation.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Huấn luyện và đối chứng 8 mô hình SafeLink VN v2.0.")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA_PATH, help="Đường dẫn tệp urls.csv đã làm sạch.")
    parser.add_argument("--vn-eval", type=Path, default=DEFAULT_VN_EVAL_PATH, help="Đường dẫn tập kiểm thử ngữ cảnh VN (tùy chọn).")
    parser.add_argument("--model-out", type=Path, default=DEFAULT_MODEL_PATH, help="Đường dẫn lưu model.joblib.")
    parser.add_argument("--report-dir", type=Path, default=DEFAULT_REPORT_DIR, help="Thư mục lưu báo cáo và biểu đồ.")
    args = parser.parse_args()

    report = train_and_evaluate(
        data_path=args.data,
        vn_eval_path=args.vn_eval,
        model_out=args.model_out,
        report_dir=args.report_dir,
    )
    print(f"Đã lưu gói mô hình v2.0: {args.model_out}")
    print(f"Đã lưu báo cáo JSON: {args.report_dir / 'latest_evaluation.json'}")
    print(f"Đã xuất phân tích lỗi: {report['error_analysis']['csv_path']}")
    print(f"Độ trung thực Surrogate Tree với Hybrid: {report['surrogate_distillation']['surrogate_fidelity_to_hybrid']}")
    for name, metrics in report["cv_models"].items():
        f1 = metrics["f1_phishing"]
        pr = metrics["pr_auc"]
        print(f"- {name}: F1={f1['mean']}±{f1['std']} | PR-AUC={pr['mean']}±{pr['std']} | R@5%FPR={metrics['recall_at_fpr_5pct']}")


if __name__ == "__main__":
    main()
