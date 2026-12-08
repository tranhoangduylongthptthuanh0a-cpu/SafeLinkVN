"""Train an explainable decision tree from a documented local CSV."""

import csv
import json
from pathlib import Path
from urllib.parse import urlsplit

import joblib
from sklearn.dummy import DummyClassifier
from sklearn.metrics import (
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import GroupShuffleSplit
from sklearn.tree import DecisionTreeClassifier

from feature_extraction import FEATURE_NAMES, extract_features


ROOT = Path(__file__).resolve().parent
DATA_PATH = ROOT / "data" / "urls.csv"
MODEL_PATH = ROOT / "model.joblib"
REPORT_PATH = ROOT / "reports" / "latest_evaluation.json"
REQUIRED_COLUMNS = {"url", "label", "source", "source_date"}


def load_rows():
    if not DATA_PATH.exists():
        raise SystemExit(
            "Chưa có data/urls.csv. Hãy tạo dữ liệu có nguồn được ghi trong "
            "data/PROVENANCE.md; không dùng dòng dữ liệu tự tạo làm kết quả nghiên cứu."
        )
    with DATA_PATH.open("r", encoding="utf-8-sig", newline="") as stream:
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
            except ValueError as exc:
                raise SystemExit(f"Dòng {line_number}: {exc}") from exc
            key = url.strip()
            if key in seen:
                continue
            seen.add(key)
            host = (urlsplit(url).hostname or "").lower()
            rows.append({"features": features, "label": label, "host": host})
    if len(rows) < 20:
        raise SystemExit("Cần ít nhất 20 URL duy nhất để chạy thử kỹ thuật; đây không phải mức mẫu được nhà trường quy định.")
    labels = [row["label"] for row in rows]
    if set(labels) != {0, 1}:
        raise SystemExit("Dữ liệu cần có cả nhãn 0 (benign) và 1 (phishing).")
    if min(labels.count(0), labels.count(1)) < 5:
        raise SystemExit("Cần ít nhất 5 dòng ở mỗi lớp để chương trình thử tách dữ liệu.")
    if len({row["host"] for row in rows}) < 6:
        raise SystemExit("Cần ít nhất 6 hostname khác nhau để thử tách theo hostname.")
    return rows


def main():
    rows = load_rows()
    x = [[row["features"][name] for name in FEATURE_NAMES] for row in rows]
    y = [row["label"] for row in rows]
    groups = [row["host"] for row in rows]

    splitter = GroupShuffleSplit(n_splits=30, test_size=0.25, random_state=42)
    split = None
    for train_idx, test_idx in splitter.split(x, y, groups):
        train_labels = {y[i] for i in train_idx}
        test_labels = {y[i] for i in test_idx}
        if train_labels == {0, 1} and test_labels == {0, 1}:
            split = (train_idx, test_idx)
            break
    if split is None:
        raise SystemExit("Không tìm được phép tách theo hostname có đủ hai lớp. Cần thêm dữ liệu có nguồn, không đổi nhãn để ép chạy.")

    train_idx, test_idx = split
    evaluation_model = DecisionTreeClassifier(
        max_depth=5, min_samples_leaf=3, class_weight="balanced", random_state=42
    )
    evaluation_model.fit([x[i] for i in train_idx], [y[i] for i in train_idx])
    predictions = evaluation_model.predict([x[i] for i in test_idx])
    truth = [y[i] for i in test_idx]

    baseline = DummyClassifier(strategy="most_frequent")
    baseline.fit([x[i] for i in train_idx], [y[i] for i in train_idx])
    baseline_predictions = baseline.predict([x[i] for i in test_idx])

    def score_pack(actual, predicted):
        return {
            "precision_phishing": precision_score(actual, predicted, pos_label=1, zero_division=0),
            "recall_phishing": recall_score(actual, predicted, pos_label=1, zero_division=0),
            "f1_phishing": f1_score(actual, predicted, pos_label=1, zero_division=0),
            "balanced_accuracy": balanced_accuracy_score(actual, predicted),
            "confusion_matrix_labels_0_then_1": confusion_matrix(actual, predicted, labels=[0, 1]).tolist(),
        }

    report = {
        "note": "Kết quả tự sinh khi người dùng chạy chương trình trên data/urls.csv; chưa có số liệu được điền sẵn.",
        "split": "GroupShuffleSplit by exact hostname; test_size=0.25; random_state=42",
        "unique_urls": len(rows),
        "unique_hostnames": len(set(groups)),
        "train_rows": len(train_idx),
        "test_rows": len(test_idx),
        "train_hostnames": len({groups[i] for i in train_idx}),
        "test_hostnames": len({groups[i] for i in test_idx}),
        "decision_tree": score_pack(truth, predictions),
        "majority_class_baseline": score_pack(truth, baseline_predictions),
    }

    deployed_model = DecisionTreeClassifier(
        max_depth=5, min_samples_leaf=3, class_weight="balanced", random_state=42
    )
    deployed_model.fit(x, y)
    joblib.dump(deployed_model, MODEL_PATH)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Đã lưu mô hình: {MODEL_PATH}")
    print(f"Đã lưu đánh giá thực tế của lần chạy: {REPORT_PATH}")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
