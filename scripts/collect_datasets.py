"""Collect, normalize, verify domain disjointness, and export open-licensed datasets for SafeLink VN.

Note: This standalone data-preparation script fetches public feeds/datasets into `data/raw/`
(gitignored) when run with `--download`. Core runtime/training modules (`feature_extraction.py`,
`models.py`, `train_model.py`, `app.py`) remain 100% offline.
"""

from __future__ import annotations

import argparse
import csv
from datetime import date
import hashlib
import io
import json
import os
from pathlib import Path
import random
import sys
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from feature_extraction import get_registered_domain, validate_url_text
from prepare_dataset import audit_shortcut_bias, compute_sha256, prepare_dataset

RAW_DIR = Path("data/raw")

HANNOUSSE_TRAIN_URL = (
    "https://huggingface.co/datasets/pirocheto/phishing-url/resolve/main/data/train.parquet"
)
HANNOUSSE_TEST_URL = (
    "https://huggingface.co/datasets/pirocheto/phishing-url/resolve/main/data/test.parquet"
)
PHISHVN_ZIP_URL = (
    "https://data.mendeley.com/public-files/datasets/b97hxbxtpd/files/"
    "141143a0-ba1b-4745-bc88-3b136434506f/file_downloaded"
)
OPENPHISH_FEED_URL = (
    "https://raw.githubusercontent.com/openphish/public_feed/refs/heads/main/feed.txt"
)


def _download_file(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        dest.write_bytes(resp.read())


def _normalize_date(raw_date: str, fallback: str) -> str:
    txt = (raw_date or "").strip()
    if not txt or txt.lower() == "nan":
        return fallback
    # Handle dd/mm/yyyy from PhishVN
    if "/" in txt and len(txt) == 10:
        parts = txt.split("/")
        if len(parts) == 3 and len(parts[2]) == 4:
            return f"{parts[2]}-{parts[1].zfill(2)}-{parts[0].zfill(2)}"
    return txt[:10]


def _load_hannousse(raw_dir: Path) -> tuple[list[dict], dict]:
    csv_cache = raw_dir / "hannousse_urls.csv"
    if not csv_cache.exists():
        try:
            import pandas as pd  # optional helper for parquet export
        except ImportError as exc:
            raise SystemExit(
                "Cần pandas + pyarrow để đọc tệp parquet Hannousse2021 (hoặc tạo data/raw/hannousse_urls.csv trước)."
            ) from exc
        df = pd.concat(
            [
                pd.read_parquet(raw_dir / "hannousse_train.parquet"),
                pd.read_parquet(raw_dir / "hannousse_test.parquet"),
            ],
            ignore_index=True,
        )
        df[["url", "status"]].to_csv(csv_cache, index=False)

    rows: list[dict] = []
    dropped = 0
    with csv_cache.open("r", encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            raw_url = (row.get("url") or "").strip()
            status = (row.get("status") or "").strip().lower()
            label = 1 if status == "phishing" else 0
            try:
                norm_url = validate_url_text(raw_url)
            except ValueError:
                dropped += 1
                continue
            rows.append({
                "url": norm_url,
                "label": label,
                "source": "hannousse2021_cc_by_4",
                "source_date": "2021-09-01",
            })
    meta = {
        "train_parquet_sha256": compute_sha256(raw_dir / "hannousse_train.parquet")
        if (raw_dir / "hannousse_train.parquet").exists()
        else None,
        "test_parquet_sha256": compute_sha256(raw_dir / "hannousse_test.parquet")
        if (raw_dir / "hannousse_test.parquet").exists()
        else None,
        "valid_rows": len(rows),
        "dropped_invalid": dropped,
    }
    return rows, meta


def _load_openphish(raw_dir: Path, retrieved_date: str) -> tuple[list[dict], dict]:
    feed_path = raw_dir / "openphish_feed.txt"
    rows: list[dict] = []
    dropped = 0
    for line in feed_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        raw_url = line.strip()
        if not raw_url:
            continue
        try:
            norm_url = validate_url_text(raw_url)
        except ValueError:
            dropped += 1
            continue
        rows.append({
            "url": norm_url,
            "label": 1,
            "source": "openphish_community_feed",
            "source_date": retrieved_date,
        })
    meta = {
        "raw_sha256": compute_sha256(feed_path),
        "valid_rows": len(rows),
        "dropped_invalid": dropped,
    }
    return rows, meta


def _load_phishvn_verified_core(raw_dir: Path, seed: int = 42) -> tuple[list[dict], list[dict], dict]:
    zip_path = raw_dir / "PhishVN_v3.1.1_open.zip"
    if not zip_path.exists():
        raise SystemExit(f"Thiếu {zip_path}. Chạy với --download để tải PhishVN v3.1.1.")

    verified_sources = {"tinnhiemmang", "tinnhiem_web", "tinnhiem_org", "tranco_vn"}
    train_phish: list[dict] = []
    train_benign: list[dict] = []
    eval_phish: list[dict] = []
    eval_benign: list[dict] = []
    dropped = 0
    scheme_prefixed_benign = 0
    scheme_prefixed_phishing = 0

    with zipfile.ZipFile(zip_path) as zf:
        with zf.open("data/dataset_url.csv") as raw_stream:
            reader = csv.DictReader(io.TextIOWrapper(raw_stream, encoding="utf-8-sig"))
            for row in reader:
                src = (row.get("source") or "").strip()
                if src not in verified_sources:
                    continue
                raw_url = (row.get("url") or "").strip()
                had_scheme = raw_url.lower().startswith(("http://", "https://"))
                cand_url = raw_url if had_scheme else f"https://{raw_url}"
                try:
                    norm_url = validate_url_text(cand_url)
                    _ = get_registered_domain(norm_url)
                except ValueError:
                    dropped += 1
                    continue

                label = 1 if (row.get("label") or "").strip().lower() == "phishing" else 0
                if not had_scheme:
                    if label == 1:
                        scheme_prefixed_phishing += 1
                    else:
                        scheme_prefixed_benign += 1

                tier = (row.get("tier") or "").strip() or "verified"
                rec = {
                    "url": norm_url,
                    "label": label,
                    "source": f"phishvn_v3.1.1_{src}_{tier}",
                    "source_date": _normalize_date(row.get("collected_at", ""), "2026-11-16"),
                }
                split_name = (row.get("split") or "").strip().lower()
                if split_name == "train":
                    (train_phish if label == 1 else train_benign).append(rec)
                else:
                    (eval_phish if label == 1 else eval_benign).append(rec)

    rng = random.Random(seed)
    # Balance PhishVN benign sample 1:1 against verified NCSC phishing in each partition
    rng.shuffle(train_benign)
    train_benign_bal = train_benign[: len(train_phish)]

    rng.shuffle(eval_benign)
    eval_benign_bal = eval_benign[: len(eval_phish)]

    train_vn = train_phish + train_benign_bal
    eval_vn = eval_phish + eval_benign_bal
    rng.shuffle(train_vn)
    rng.shuffle(eval_vn)

    meta = {
        "zip_sha256": compute_sha256(zip_path),
        "dropped_invalid": dropped,
        "scheme_prefixed_benign": scheme_prefixed_benign,
        "scheme_prefixed_phishing": scheme_prefixed_phishing,
        "train_phish_available": len(train_phish),
        "train_benign_available": len(train_benign),
        "train_selected": len(train_vn),
        "eval_phish_available": len(eval_phish),
        "eval_benign_available": len(eval_benign),
        "eval_selected": len(eval_vn),
    }
    return train_vn, eval_vn, meta


def _write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["url", "label", "source", "source_date"])
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Thu thập và chuẩn hóa tập dữ liệu mở cho SafeLink VN.")
    parser.add_argument("--download", action="store_true", help="Tải lại tệp gốc vào data/raw/.")
    parser.add_argument("--seed", type=int, default=42, help="Seed ngẫu nhiên.")
    args = parser.parse_args()

    os.chdir(ROOT)
    retrieved_date = date.today().isoformat()
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    if args.download:
        _download_file(HANNOUSSE_TRAIN_URL, RAW_DIR / "hannousse_train.parquet")
        _download_file(HANNOUSSE_TEST_URL, RAW_DIR / "hannousse_test.parquet")
        _download_file(PHISHVN_ZIP_URL, RAW_DIR / "PhishVN_v3.1.1_open.zip")
        _download_file(OPENPHISH_FEED_URL, RAW_DIR / "openphish_feed.txt")

    hannousse_rows, hannousse_meta = _load_hannousse(RAW_DIR)
    openphish_rows, openphish_meta = _load_openphish(RAW_DIR, retrieved_date=retrieved_date)
    phishvn_train_rows, phishvn_eval_rows, phishvn_meta = _load_phishvn_verified_core(
        RAW_DIR, seed=args.seed
    )

    # First ensure zero eTLD+1 domain leakage between train pool and independent vn_eval set
    eval_domains = {get_registered_domain(r["url"]) for r in phishvn_eval_rows}
    hannousse_filtered = [
        r for r in hannousse_rows if get_registered_domain(r["url"]) not in eval_domains
    ]
    openphish_filtered = [
        r for r in openphish_rows if get_registered_domain(r["url"]) not in eval_domains
    ]
    removed_for_eval_disjoint = (
        len(hannousse_rows) - len(hannousse_filtered) + len(openphish_rows) - len(openphish_filtered)
    )

    # Write stage CSVs in data/raw/ so prepare_dataset computes per-source SHA-256 and manifest
    stage_han = RAW_DIR / "stage_hannousse.csv"
    stage_op = RAW_DIR / "stage_openphish.csv"
    stage_pv_tr = RAW_DIR / "stage_phishvn_train.csv"
    stage_pv_ev = RAW_DIR / "stage_phishvn_vn_eval.csv"

    _write_csv(stage_han, hannousse_filtered)
    _write_csv(stage_op, openphish_filtered)
    _write_csv(stage_pv_tr, phishvn_train_rows)
    _write_csv(stage_pv_ev, phishvn_eval_rows)

    train_out = Path("data/urls.csv")
    vn_eval_out = Path("data/vn_eval.csv")

    train_summary = prepare_dataset(
        input_files=[stage_han, stage_op, stage_pv_tr],
        output=train_out,
        seed=args.seed,
    )

    # Prepare independent vn_eval.csv cleanly and write companion manifest
    eval_summary_tmp = prepare_dataset(
        input_files=[stage_pv_ev],
        output=vn_eval_out,
        seed=args.seed,
    )
    # Restore dataset_manifest.json specifically for main data/urls.csv and write vn_eval_manifest.json
    vn_manifest_path = Path("data/vn_eval_manifest.json")
    eval_summary_tmp["manifest_path"] = str(vn_manifest_path)
    vn_manifest_path.write_text(
        json.dumps(eval_summary_tmp, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    main_manifest_path = Path("data/dataset_manifest.json")
    train_summary["manifest_path"] = str(main_manifest_path)
    train_summary["vn_eval_disjoint_removed_from_train"] = removed_for_eval_disjoint
    train_summary["raw_sources_metadata"] = {
        "hannousse2021": hannousse_meta,
        "openphish": openphish_meta,
        "phishvn_v3_1_1": phishvn_meta,
    }
    main_manifest_path.write_text(
        json.dumps(train_summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # Assert strict eTLD+1 domain disjointness between data/urls.csv and data/vn_eval.csv
    with train_out.open("r", encoding="utf-8-sig", newline="") as s1:
        train_doms = {get_registered_domain(r["url"]) for r in csv.DictReader(s1)}
    with vn_eval_out.open("r", encoding="utf-8-sig", newline="") as s2:
        vn_doms = {get_registered_domain(r["url"]) for r in csv.DictReader(s2)}
    overlap = train_doms & vn_doms
    assert not overlap, f"Domain overlap detected between train and vn_eval: {list(overlap)[:5]}"

    print(f"OK: {train_out} -> {train_summary['total_written']} rows ({len(train_doms)} unique domains)")
    print(f"OK: {vn_eval_out} -> {eval_summary_tmp['total_written']} rows ({len(vn_doms)} unique domains)")
    print("Domain overlap train vs vn_eval:", len(overlap))
    print("Train bias audit:", train_summary["bias_audit"])
    print("VN-eval bias audit:", eval_summary_tmp["bias_audit"])


if __name__ == "__main__":
    main()
