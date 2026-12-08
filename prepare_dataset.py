"""Prepare, validate, deduplicate, audit shortcut bias, and export manifest offline."""

import argparse
import csv
from datetime import date, datetime, timezone
import hashlib
import json
from pathlib import Path
import random

from feature_extraction import extract_features, validate_url_text


URL_COL_CANDIDATES = ("url", "URL", "Url", "link", "domain_url")
LABEL_COL_CANDIDATES = ("label", "Label", "status", "class", "target", "Result", "type")

PHISHING_TOKENS = {"1", "phishing", "phish", "malicious", "bad", "spam", "true", "yes"}
BENIGN_TOKENS = {"0", "benign", "legitimate", "legit", "good", "safe", "clean", "false", "no", "-1"}


def compute_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _find_column(fieldnames: list[str] | None, candidates: tuple[str, ...]) -> str | None:
    if not fieldnames:
        return None
    lower_map = {col.strip().lower(): col for col in fieldnames}
    for cand in candidates:
        if cand in fieldnames:
            return cand
        if cand.lower() in lower_map:
            return lower_map[cand.lower()]
    return None


def _parse_label(raw_value: str, invert_label: bool) -> int | None:
    token = (raw_value or "").strip().lower()
    if token in PHISHING_TOKENS:
        label = 1
    elif token in BENIGN_TOKENS:
        label = 0
    else:
        return None
    return 1 - label if invert_label else label


def _read_labeled_csv(
    path: Path,
    default_source: str,
    default_date: str,
    invert_label: bool = False,
    fixed_label: int | None = None,
) -> tuple[list[dict], dict]:
    if not path.exists():
        raise SystemExit(f"Không tìm thấy tệp dữ liệu đầu vào: {path}")

    sha256 = compute_sha256(path)
    kept: list[dict] = []
    dropped_no_scheme = 0
    dropped_invalid_url = 0
    dropped_invalid_label = 0
    total = 0

    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        url_col = _find_column(reader.fieldnames, URL_COL_CANDIDATES)
        if not url_col:
            raise SystemExit(f"Tệp {path} thiếu cột URL ({', '.join(URL_COL_CANDIDATES)}).")
        label_col = None if fixed_label is not None else _find_column(reader.fieldnames, LABEL_COL_CANDIDATES)
        if fixed_label is None and not label_col:
            raise SystemExit(f"Tệp {path} thiếu cột nhãn ({', '.join(LABEL_COL_CANDIDATES)}).")

        for row in reader:
            total += 1
            raw_url = (row.get(url_col) or "").strip()
            if not (raw_url.lower().startswith("http://") or raw_url.lower().startswith("https://")):
                dropped_no_scheme += 1
                continue
            try:
                norm_url = validate_url_text(raw_url)
            except ValueError:
                dropped_invalid_url += 1
                continue

            if fixed_label is not None:
                label = fixed_label
            else:
                parsed_label = _parse_label(row.get(label_col, ""), invert_label)
                if parsed_label is None:
                    dropped_invalid_label += 1
                    continue
                label = parsed_label

            source = (row.get("source") or default_source).strip() or default_source
            src_date = (row.get("source_date") or default_date).strip() or default_date
            kept.append({
                "url": norm_url,
                "label": label,
                "source": source,
                "source_date": src_date,
            })

    stats = {
        "file": str(path),
        "sha256": sha256,
        "total_rows": total,
        "valid_rows": len(kept),
        "dropped_no_scheme": dropped_no_scheme,
        "dropped_invalid_url": dropped_invalid_url,
        "dropped_invalid_label": dropped_invalid_label,
    }
    return kept, stats


def audit_shortcut_bias(rows: list[dict]) -> dict:
    """Check whether HTTPS or non-root path rates differ sharply between classes."""
    by_label = {0: [], 1: []}
    for row in rows:
        feats = extract_features(row["url"])
        by_label[row["label"]].append(feats)

    def _rates(items: list[dict]) -> dict:
        if not items:
            return {"count": 0, "https_rate": 0.0, "non_root_path_rate": 0.0}
        n = len(items)
        https_rate = sum(1 for f in items if f["uses_https"] == 1) / n
        path_rate = sum(1 for f in items if f["path_length"] > 1) / n
        return {
            "count": n,
            "https_rate": round(https_rate, 4),
            "non_root_path_rate": round(path_rate, 4),
        }

    r0 = _rates(by_label[0])
    r1 = _rates(by_label[1])
    https_gap = round(abs(r0["https_rate"] - r1["https_rate"]), 4)
    path_gap = round(abs(r0["non_root_path_rate"] - r1["non_root_path_rate"]), 4)
    warnings = []
    if https_gap > 0.30:
        warnings.append(
            f"CẢNH BÁO SHORTCUT BIAS: Chênh lệch tỷ lệ uses_https giữa 2 lớp là {https_gap:.1%} (>30%). "
            "Mô hình dễ học vẹt giao thức HTTP/HTTPS thay vì cấu trúc giả mạo."
        )
    if path_gap > 0.30:
        warnings.append(
            f"CẢNH BÁO SHORTCUT BIAS: Chênh lệch tỷ lệ URL có đường dẫn (path_length > 1) là {path_gap:.1%} (>30%). "
            "Tránh ghép URL phishing có path dài với benign chỉ toàn trang chủ."
        )
    return {
        "benign": r0,
        "phishing": r1,
        "https_rate_gap": https_gap,
        "non_root_path_rate_gap": path_gap,
        "warnings": warnings,
    }


def prepare_dataset(
    input_files: list[Path] | None = None,
    phishing_csv: Path | None = None,
    benign_csv: Path | None = None,
    source: str = "external_dataset",
    source_date: str | None = None,
    output: Path = Path("data/urls.csv"),
    invert_label: bool = False,
    max_per_class: int | None = None,
    seed: int = 42,
) -> dict:
    """Load, validate, remove label conflicts & duplicates, balance, write CSV + manifest."""
    resolved_date = source_date or date.today().isoformat()
    all_rows: list[dict] = []
    file_audits: list[dict] = []

    if input_files:
        for fpath in input_files:
            rows, stats = _read_labeled_csv(
                fpath,
                default_source=source,
                default_date=resolved_date,
                invert_label=invert_label,
            )
            all_rows.extend(rows)
            file_audits.append(stats)

    if phishing_csv:
        rows, stats = _read_labeled_csv(
            phishing_csv,
            default_source=f"{source}_phishing",
            default_date=resolved_date,
            fixed_label=1,
        )
        all_rows.extend(rows)
        file_audits.append(stats)

    if benign_csv:
        rows, stats = _read_labeled_csv(
            benign_csv,
            default_source=f"{source}_benign",
            default_date=resolved_date,
            fixed_label=0,
        )
        all_rows.extend(rows)
        file_audits.append(stats)

    if not all_rows:
        raise SystemExit("Không đọc được dòng URL hợp lệ nào từ các tệp đầu vào.")

    # Detect and exclude URLs that appear with conflicting labels (both 0 and 1)
    labels_by_url: dict[str, set[int]] = {}
    for row in all_rows:
        labels_by_url.setdefault(row["url"], set()).add(row["label"])
    conflicting_urls = {u for u, lbls in labels_by_url.items() if len(lbls) > 1}

    seen_urls: set[str] = set()
    deduped: list[dict] = []
    dup_count = 0
    conflict_rows_removed = 0
    for row in all_rows:
        if row["url"] in conflicting_urls:
            conflict_rows_removed += 1
            continue
        if row["url"] in seen_urls:
            dup_count += 1
            continue
        seen_urls.add(row["url"])
        deduped.append(row)

    if max_per_class is not None and max_per_class > 0:
        rng = random.Random(seed)
        c0 = [r for r in deduped if r["label"] == 0]
        c1 = [r for r in deduped if r["label"] == 1]
        if len(c0) > max_per_class:
            c0 = rng.sample(c0, max_per_class)
        if len(c1) > max_per_class:
            c1 = rng.sample(c1, max_per_class)
        deduped = c0 + c1
        rng.shuffle(deduped)

    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["url", "label", "source", "source_date"])
        writer.writeheader()
        writer.writerows(deduped)

    bias_report = audit_shortcut_bias(deduped)
    manifest_path = output.parent / "dataset_manifest.json"
    summary = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "output": str(output),
        "output_sha256": compute_sha256(output),
        "total_written": len(deduped),
        "duplicates_removed": dup_count,
        "label_conflicts_removed": len(conflicting_urls),
        "conflicting_rows_dropped": conflict_rows_removed,
        "input_files": file_audits,
        "bias_audit": bias_report,
        "manifest_path": str(manifest_path),
    }
    manifest_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Chuẩn hóa, loại xung đột nhãn, khử trùng lặp và kiểm tra thiên lệch dữ liệu URL ngoại tuyến. "
            "Lưu ý: với bộ PhiUSIIL (1=legitimate, 0=phishing), cần bật --invert-label."
        )
    )
    parser.add_argument("--input", nargs="+", type=Path, help="Một hoặc nhiều tệp CSV đã có cột url và label.")
    parser.add_argument("--phishing-csv", type=Path, help="Tệp CSV chỉ chứa URL phishing (gán nhãn 1).")
    parser.add_argument("--benign-csv", type=Path, help="Tệp CSV chỉ chứa URL benign (gán nhãn 0).")
    parser.add_argument("--source", default="public_dataset", help="Tên nguồn mặc định nếu CSV không có cột source.")
    parser.add_argument("--source-date", default=date.today().isoformat(), help="Ngày tải/nguồn (YYYY-MM-DD).")
    parser.add_argument("--output", type=Path, default=Path("data/urls.csv"), help="Đường dẫn tệp CSV đầu ra.")
    parser.add_argument(
        "--invert-label",
        action="store_true",
        help="Đảo nhãn 0<->1 (bắt buộc nếu nguồn dùng quy ước 1=legitimate, 0=phishing như PhiUSIIL).",
    )
    parser.add_argument("--max-per-class", type=int, default=None, help="Giới hạn số mẫu tối đa mỗi lớp (lấy mẫu ngẫu nhiên có seed).")
    parser.add_argument("--seed", type=int, default=42, help="Seed ngẫu nhiên khi lấy mẫu.")

    args = parser.parse_args()
    if not args.input and not (args.phishing_csv or args.benign_csv):
        parser.error("Cần truyền ít nhất --input hoặc --phishing-csv / --benign-csv.")

    summary = prepare_dataset(
        input_files=args.input,
        phishing_csv=args.phishing_csv,
        benign_csv=args.benign_csv,
        source=args.source,
        source_date=args.source_date,
        output=args.output,
        invert_label=args.invert_label,
        max_per_class=args.max_per_class,
        seed=args.seed,
    )

    print("=== KẾT QUẢ CHUẨN BỊ DỮ LIỆU ===")
    print(
        f"Tệp xuất: {summary['output']} ({summary['total_written']} URL duy nhất, "
        f"loại {summary['duplicates_removed']} dòng trùng, {summary['label_conflicts_removed']} URL xung đột nhãn)"
    )
    print(f"Manifest: {summary['manifest_path']}")
    for item in summary["input_files"]:
        print(
            f"- {item['file']} | SHA-256: {item['sha256'][:16]}... | "
            f"hợp lệ {item['valid_rows']}/{item['total_rows']} "
            f"(thiếu http/https: {item['dropped_no_scheme']}, lỗi cấu trúc: {item['dropped_invalid_url']}, lỗi nhãn: {item['dropped_invalid_label']})"
        )
    bias = summary["bias_audit"]
    print(
        f"Lớp 0 (benign): {bias['benign']['count']} mẫu | HTTPS={bias['benign']['https_rate']:.1%} | Path>1={bias['benign']['non_root_path_rate']:.1%}"
    )
    print(
        f"Lớp 1 (phishing): {bias['phishing']['count']} mẫu | HTTPS={bias['phishing']['https_rate']:.1%} | Path>1={bias['phishing']['non_root_path_rate']:.1%}"
    )
    for warn in bias["warnings"]:
        print(warn)


if __name__ == "__main__":
    main()
