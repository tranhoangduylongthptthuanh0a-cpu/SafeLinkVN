"""Automated unit and integration tests for SafeLink VN v2.0 (runs strictly on tmp fixtures)."""

import csv
import json
from pathlib import Path
import sys

import pytest

STARTER_ROOT = Path(__file__).resolve().parents[1]
if str(STARTER_ROOT) not in sys.path:
    sys.path.insert(0, str(STARTER_ROOT))

import app as flask_app_module
from feature_extraction import (
    FEATURE_NAMES,
    defang_url,
    extract_features,
    extract_urls_from_text,
    get_registered_domain,
    inspect_url_anatomy,
    parse_domain_parts,
    strip_scheme_for_ngram,
    validate_url_text,
)
import joblib
import predict as predict_cli
from prepare_dataset import prepare_dataset
from train_model import train_and_evaluate


def test_parse_domain_parts_and_subdomain_count_vn():
    parts_school = parse_domain_parts("thptthuanhoa.edu.vn")
    assert parts_school["registered_domain"] == "thptthuanhoa.edu.vn"
    assert parts_school["suffix"] == "edu.vn"
    assert parts_school["subdomain"] == ""

    f_school = extract_features("https://thptthuanhoa.edu.vn/tin-tuc")
    assert f_school["subdomain_count"] == 0
    assert f_school["is_vn_official_tld"] == 1

    f_bank = extract_features("https://portal.vietcombank.com.vn/login")
    assert f_bank["subdomain_count"] == 1
    assert f_bank["brand_in_host_wrong_domain"] == 0
    assert f_bank["brand_in_path_with_action"] == 0
    assert f_bank["brand_typosquat_similarity"] == 0.0

    f_uk = extract_features("https://www.bbc.co.uk/news")
    assert f_uk["subdomain_count"] == 1

    f_ip = extract_features("http://192.0.2.45:8080/login")
    assert f_ip["host_is_ip"] == 1
    assert f_ip["subdomain_count"] == 0
    assert f_ip["has_unusual_port"] == 1
    assert get_registered_domain("http://192.0.2.45:8080/login") == "192.0.2.45"


def test_shorteners_including_www_and_vn():
    for url in (
        "https://bit.ly/abc123",
        "https://www.bit.ly/abc123",
        "https://bom.so/khuyenmai",
        "https://s.net.vn/test",
        "https://byvn.net/abc12",
        "https://s.shopee.vn/123abc",
        "https://vn.shp.ee/abc",
        "https://forms.gle/abcdef123",
    ):
        assert extract_features(url)["uses_shortener"] == 1

    assert extract_features("https://vnexpress.net/thoi-su")["uses_shortener"] == 0
    assert extract_features("https://shopee.vn/dien-thoai-phu-kien-cat.11036030")["uses_shortener"] == 0


def test_vn_news_false_positive_fixes_and_adversarial_variants():
    # Official .gov.vn site (must NOT match dichvucong inside registered domain)
    gov_feats = extract_features("https://dichvucong.gov.vn/p/home/dvc-trang-chu.html")
    assert gov_feats["is_vn_official_tld"] == 1
    assert gov_feats["has_vn_suspicious_word"] == 0
    assert gov_feats["brand_in_host_wrong_domain"] == 0
    assert gov_feats["brand_in_path_with_action"] == 0
    assert gov_feats["fake_gov_edu_pattern"] == 0

    # Official HTTPS bank login must NOT trigger 'bank'/'login' keyword false positive
    vcb_home = extract_features("https://www.vietcombank.com.vn/")
    assert vcb_home["has_suspicious_word"] == 0
    assert vcb_home["brand_in_host_wrong_domain"] == 0

    vcb_portal = extract_features("https://portal.vietcombank.com.vn/login")
    assert vcb_portal["has_suspicious_word"] == 0
    assert vcb_portal["brand_in_host_wrong_domain"] == 0

    # Cyrillic homoglyph spoofing attack MUST trigger punycode, wrong brand & 100% similarity
    cyril_phish = extract_features("https://vietcоmbank.com.vn/login")
    assert cyril_phish["has_punycode"] == 1
    assert cyril_phish["brand_in_host_wrong_domain"] == 1
    assert cyril_phish["brand_typosquat_similarity"] == 1.0

    # News article mentioning bank/dichvucong/vneid MUST NOT trigger host brand/fake_gov false positives
    news_bank = extract_features("https://vnexpress.net/vietcombank-tang-lai-suat-tiet-kiem-4700000.html")
    assert news_bank["brand_in_host_wrong_domain"] == 0
    assert news_bank["brand_in_path_with_action"] == 0

    news_vneid = extract_features("https://tuoitre.vn/huong-dan-cap-nhat-dichvucong-vneid-muc-2.htm")
    assert news_vneid["brand_in_host_wrong_domain"] == 0
    assert news_vneid["fake_gov_edu_pattern"] == 0

    # Leet-speak 1->i bank spoofing
    phish_v1et = extract_features("http://v1etcombank-login.xyz/xacminh")
    assert phish_v1et["brand_in_host_wrong_domain"] == 1
    assert phish_v1et["brand_typosquat_similarity"] >= 0.9
    assert phish_v1et["has_vn_suspicious_word"] == 1

    # 4-char brand spoofing m0mo
    phish_m0mo = extract_features("http://m0mo-quatang.top/nhanthuong")
    assert phish_m0mo["brand_in_host_wrong_domain"] == 1
    assert phish_m0mo["brand_typosquat_similarity"] >= 0.9
    assert phish_m0mo["has_vn_suspicious_word"] == 1

    # Accented IDN punycode domain
    phish_idn = extract_features("https://ngânhàng.vn/dangnhap")
    assert phish_idn["has_punycode"] == 1
    assert phish_idn["has_vn_suspicious_word"] == 1

    # Fake gov-vn pattern on .info domain
    fake_gov = extract_features("https://dichvucong-gov-vn.info/ho-so/vneid")
    assert fake_gov["is_vn_official_tld"] == 0
    assert fake_gov["fake_gov_edu_pattern"] == 1
    assert fake_gov["brand_in_host_wrong_domain"] == 1


def test_validate_url_defang_and_strip_scheme():
    with pytest.raises(ValueError):
        validate_url_text("ftp://example.com")
    with pytest.raises(ValueError):
        validate_url_text("https://example.com/has space")
    with pytest.raises(ValueError):
        validate_url_text("http://")

    assert defang_url("https://vietc0mbank.xyz/dangnhap?a=1") == "hxxps://vietc0mbank[.]xyz/dangnhap?a=1"
    assert strip_scheme_for_ngram("HTTPS://NgânHàng.VN/Login") == "nganhang.vn/login"
    assert len(extract_features("https://example.com/a/b")) == len(FEATURE_NAMES) == 24

    # URL anatomy and SMS message URL extraction
    anat_idn = inspect_url_anatomy("https://ngânhàng.vn/dangnhap")
    assert anat_idn["is_idn"] is True
    assert anat_idn["ascii_host"].startswith("xn--")
    assert anat_idn["registered_domain_status"] == "warn"

    anat_gov = inspect_url_anatomy("https://dichvucong.gov.vn/p/home/dvc-trang-chu.html")
    assert anat_gov["registered_domain_status"] == "safe"
    assert anat_gov["brand_note"] == ""

    anat_phish = inspect_url_anatomy("http://v1etcombank-login.xyz/xacminh")
    assert anat_phish["registered_domain_status"] == "danger"
    assert "vietcombank" in anat_phish["brand_note"]

    anat_homoglyph = inspect_url_anatomy("https://vietcоmbank.com.vn/login")
    assert anat_homoglyph["has_homoglyph"] is True
    assert anat_homoglyph["registered_domain_status"] == "danger"
    assert "Homoglyph" in anat_homoglyph["brand_note"]

    sms = (
        "Cảnh báo: Truy cập http://v1etcombank-login.xyz/xacminh! "
        "Hoặc https://dichvucong.gov.vn/p/home/dvc-trang-chu.html, "
        "lặp lại http://v1etcombank-login.xyz/xacminh."
    )
    extracted = extract_urls_from_text(sms)
    assert extracted == [
        "http://v1etcombank-login.xyz/xacminh",
        "https://dichvucong.gov.vn/p/home/dvc-trang-chu.html",
    ]


def test_prepare_dataset_conflict_removal_dedup_manifest_and_bias(tmp_path: Path):
    raw1 = tmp_path / "raw_phiusiil.csv"
    with raw1.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["URL", "label"])
        writer.writerow(["https://benign-a.example.org", "1"])
        writer.writerow(["https://benign-a.example.org", "1"])  # duplicate
        writer.writerow(["https://benign-b.example.org", "1"])
        writer.writerow(["https://conflict.example.org/x", "1"])
        writer.writerow(["https://conflict.example.org/x", "0"])  # conflicting label!
        writer.writerow(["http://phish-a.xyz/login/verify/otp", "0"])
        writer.writerow(["http://phish-b.xyz/dangnhap/xacminh", "0"])
        writer.writerow(["invalid-no-scheme.com/abc", "0"])  # dropped

    out_csv = tmp_path / "urls.csv"
    summary = prepare_dataset(
        input_files=[raw1],
        source="phiusiil_test",
        source_date="2026-12-08",
        output=out_csv,
        invert_label=True,
    )
    assert summary["total_written"] == 4
    assert summary["duplicates_removed"] == 1
    assert summary["label_conflicts_removed"] == 1
    assert Path(summary["manifest_path"]).exists()
    assert len(summary["input_files"][0]["sha256"]) == 64
    assert len(summary["bias_audit"]["warnings"]) == 2

    with out_csv.open("r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    labels_by_url = {r["url"]: int(r["label"]) for r in rows}
    assert "https://conflict.example.org/x" not in labels_by_url
    assert labels_by_url["https://benign-a.example.org"] == 0
    assert labels_by_url["http://phish-a.xyz/login/verify/otp"] == 1


def _build_fixture_csv(path: Path, n_domains_per_class: int = 10) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["url", "label", "source", "source_date"])
        for i in range(n_domains_per_class):
            writer.writerow([f"https://truong{i}.edu.vn/thong-bao/bai-{i}", 0, "fixture", "2026-12-08"])
            writer.writerow([f"https://sub.truong{i}.edu.vn/lich-hoc/tuan-{i}", 0, "fixture", "2026-12-08"])
            writer.writerow([f"http://v1etcombank-check{i}.xyz/dangnhap?otp={i}", 1, "fixture", "2026-12-08"])
            writer.writerow([f"http://sub.v1etcombank-check{i}.xyz/xacminh/{i}", 1, "fixture", "2026-12-08"])


def test_train_and_evaluate_v2_end_to_end_and_flask_api(tmp_path: Path):
    train_csv = tmp_path / "urls.csv"
    vn_eval_csv = tmp_path / "vn_eval.csv"
    model_path = tmp_path / "model.joblib"
    report_dir = tmp_path / "reports"

    _build_fixture_csv(train_csv, n_domains_per_class=10)
    with vn_eval_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["url", "label", "source", "source_date"])
        writer.writerow(["https://truong0.edu.vn/overlap", 0, "vn_fixture", "2026-12-08"])
        writer.writerow(["https://so-gddt-mau.gov.vn/van-ban/123", 0, "vn_fixture", "2026-12-08"])
        writer.writerow(["https://nganhang-mau.com.vn/dich-vu", 0, "vn_fixture", "2026-12-08"])
        writer.writerow(["http://dichvucong-gov-vn.info/ho-so/vneid", 1, "vn_fixture", "2026-12-08"])
        writer.writerow(["http://m0mo-nhanthuong.top/xacminh?otp=9", 1, "vn_fixture", "2026-12-08"])

    report = train_and_evaluate(
        data_path=train_csv,
        vn_eval_path=vn_eval_csv,
        model_out=model_path,
        report_dir=report_dir,
    )

    assert model_path.exists()
    eval_json = report_dir / "latest_evaluation.json"
    err_csv = report_dir / "error_analysis.csv"
    rules_txt = report_dir / "decision_tree_rules.txt"
    assert eval_json.exists()
    assert err_csv.exists()
    assert rules_txt.exists()
    for fig_name in (
        "model_comparison.png",
        "ablation_vn_features.png",
        "roc_pr_curves.png",
        "confusion_matrix_comparison.png",
    ):
        assert (report_dir / "figures" / fig_name).exists()

    expected_models = {
        "majority_baseline",
        "rule_based_baseline",
        "decision_tree",
        "logistic_regression",
        "random_forest",
        "hist_gradient_boosting",
        "char_ngram_lr",
        "hybrid_vn_char_lr",
    }
    assert set(report["cv_models"].keys()) == expected_models
    assert "pr_auc" in report["cv_models"]["hybrid_vn_char_lr"]
    assert "recall_at_fpr_5pct" in report["cv_models"]["hybrid_vn_char_lr"]
    assert "surrogate_fidelity_to_hybrid" in report["surrogate_distillation"]
    assert report["stress_suite"]["total_cases"] == 12
    assert report["vn_eval"]["total_rows_loaded"] == 5
    assert report["vn_eval"]["rows_after_domain_dedup"] == 4

    # Test Flask API without model -> 503
    flask_app_module._MODEL_CACHE.update({"path": None, "mtime": None, "bundle": None})
    flask_app_module.app.config["MODEL_PATH"] = tmp_path / "missing.joblib"
    flask_app_module.app.config["REPORT_PATH"] = tmp_path / "missing.json"
    client = flask_app_module.app.test_client()

    assert client.get("/").status_code == 200
    assert client.post("/analyze", json={"url": "https://example.com"}).status_code == 503

    # Test Flask API with trained v2.0 bundle -> 200
    flask_app_module.app.config["MODEL_PATH"] = model_path
    flask_app_module.app.config["REPORT_PATH"] = eval_json

    res_single = client.post(
        "/analyze", json={"url": "http://v1etcombank-login.xyz/xacminh?otp=1"}
    )
    assert res_single.status_code == 200
    body = res_single.get_json()
    assert body["registered_domain"] == "v1etcombank-login.xyz"
    assert body["hybrid_score"] is not None
    assert isinstance(body["model_agreement"], bool)
    assert isinstance(body["suspicious_ngrams"], list)
    assert body["feature_snapshot"]["brand_typosquat_similarity"] >= 0.9
    assert body["anatomy"]["registered_domain_status"] == "danger"
    zbb = body["zero_blackbox"]
    assert zbb is not None
    assert len(zbb["all_numeric_contributions"]) == 24
    s = zbb["summary"]
    assert abs((s["intercept"] + s["numeric_total"] + s["char_ngram_total"]) - s["total_logit"]) < 1e-4
    assert s["verification_error"] < 1e-6

    # Direct Zero-Blackbox verification on saved Hybrid model
    saved_bundle = joblib.load(model_path)
    direct_zbb = saved_bundle["hybrid_model"].explain_zero_blackbox("https://dichvucong.gov.vn/p/home/dvc-trang-chu.html")
    assert direct_zbb["summary"]["verification_error"] < 1e-6

    # SMS message extraction endpoint
    res_msg = client.post(
        "/analyze-message",
        json={"text": "Kiem tra VNeID tai https://dichvucong.gov.vn/ va http://v1etcombank-login.xyz/xacminh."},
    )
    assert res_msg.status_code == 200
    msg_data = res_msg.get_json()
    assert len(msg_data["extracted_urls"]) == 2
    assert len(msg_data["results"]) == 2

    # Evaluation report and whitelisted figure endpoints
    res_eval = client.get("/evaluation-report")
    assert res_eval.status_code == 200
    assert res_eval.get_json()["available"] is True
    assert "model_comparison.png" in res_eval.get_json()["available_figures"]
    assert client.get("/reports/figures/model_comparison.png").status_code == 200
    assert client.get("/reports/figures/not_allowed.png").status_code == 404

    # Conformal calibration & adversarial suite outputs in report + conformal field in API
    assert "conformal_calibration" in report
    assert 0.0 <= report["conformal_calibration"]["tau_low"] <= report["conformal_calibration"]["tau_high"] <= 1.0
    assert report["adversarial_suite"]["total_cases"] == 6
    assert "conformal" in body
    assert body["conformal"]["zone"] in {"high", "low", "abstain"}

    # Verify offline Manifest V3 Chrome/Edge extension structure exists on repo root
    ext_manifest_path = STARTER_ROOT / "extension" / "manifest.json"
    assert ext_manifest_path.exists()
    ext_manifest = json.loads(ext_manifest_path.read_text(encoding="utf-8"))
    assert ext_manifest["manifest_version"] == 3
    assert ext_manifest["permissions"] == []
    for req_file in ("popup.html", "popup.js", "popup.css", "content.js"):
        assert (STARTER_ROOT / "extension" / req_file).exists()

    res_batch = client.post(
        "/analyze-batch",
        json={
            "urls": [
                "https://thpt-mau.edu.vn/thong-bao",
                "http://v1etcombank-login.xyz/xacminh",
                "not-a-valid-url",
            ]
        },
    )
    assert res_batch.status_code == 200
    batch_body = res_batch.get_json()
    assert len(batch_body["results"]) == 3
    assert batch_body["summary"]["error"] == 1

    res_info = client.get("/model-info")
    assert res_info.status_code == 200
    info_ok = res_info.get_json()
    assert info_ok["available"] is True
    assert info_ok["feature_count_total"] == 24
    assert info_ok["hybrid_f1"] is not None
    assert info_ok["surrogate_fidelity"] is not None

    # Test opaque shortener returns honest "medium" warning both via Flask and standalone CLI
    res_short = client.post("/analyze", json={"url": "https://bit.ly/3xAbCdE"})
    assert res_short.status_code == 200
    assert res_short.get_json()["risk_level"] == "medium"

    # Test standalone predict CLI module on the saved model bundle
    loaded_bundle, load_ms = predict_cli.load_bundle(model_path)
    assert load_ms >= 0
    pred_phish = predict_cli.predict_url("http://v1etcombank-login.xyz/xacminh", loaded_bundle)
    assert pred_phish["registered_domain"] == "v1etcombank-login.xyz"
    assert pred_phish["hybrid_score"] is not None and pred_phish["reasons"]
    assert pred_phish["risk_level"] in {"high", "medium", "low"}
    pred_short = predict_cli.predict_url("https://bit.ly/3xAbCdE", loaded_bundle)
    assert pred_short["risk_level"] == "medium"


def test_pipeline_lab_endpoints_and_live_sandbox(tmp_path: Path):
    import time

    train_csv = tmp_path / "urls.csv"
    vn_eval_csv = tmp_path / "vn_eval.csv"
    model_path = tmp_path / "model.joblib"
    report_dir = tmp_path / "reports"

    _build_fixture_csv(train_csv, n_domains_per_class=12)
    with vn_eval_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["url", "label", "source", "source_date"])
        writer.writerow(["https://so-gddt-mau.gov.vn/van-ban/123", 0, "vn_fixture", "2026-12-08"])
        writer.writerow(["https://nganhang-mau.com.vn/dich-vu", 0, "vn_fixture", "2026-12-08"])
        writer.writerow(["http://dichvucong-gov-vn.info/ho-so/vneid", 1, "vn_fixture", "2026-12-08"])
        writer.writerow(["http://m0mo-nhanthuong.top/xacminh?otp=9", 1, "vn_fixture", "2026-12-08"])
        writer.writerow(["https://thpt-mau-eval.edu.vn/lich-thi", 0, "vn_fixture", "2026-12-08"])
        writer.writerow(["http://v1etcombank-eval.xyz/otp", 1, "vn_fixture", "2026-12-08"])

    train_and_evaluate(
        data_path=train_csv,
        vn_eval_path=vn_eval_csv,
        model_out=model_path,
        report_dir=report_dir,
    )

    flask_app_module.app.config["MODEL_PATH"] = model_path
    flask_app_module.app.config["REPORT_PATH"] = report_dir / "latest_evaluation.json"
    flask_app_module.app.config["DATA_PATH"] = train_csv
    flask_app_module.app.config["VN_EVAL_PATH"] = vn_eval_csv
    client = flask_app_module.app.test_client()

    # 1. Pipeline lab page & overview
    assert client.get("/pipeline-lab").status_code == 200
    ov = client.get("/api/lab/overview")
    assert ov.status_code == 200
    ov_data = ov.get_json()
    assert ov_data["dataset"]["train_total"] == 48
    assert ov_data["dataset"]["vn_eval_total"] == 6

    # 2. Paginated defanged dataset samples
    samp = client.get("/api/lab/dataset-sample?dataset=train&label=1&limit=5&offset=0")
    assert samp.status_code == 200
    samp_data = samp.get_json()
    assert len(samp_data["rows"]) == 5
    assert all(r["label"] == 1 for r in samp_data["rows"])

    # 3. Split leakage simulation
    sp = client.post("/api/lab/split-demo", json={"seed": 42})
    assert sp.status_code == 200
    sp_data = sp.get_json()
    assert sp_data["group_split"]["leaked_domains"] == 0
    assert sp_data["random_split"]["leaked_domains"] > 0

    # 4. Feature inspector (including Cyrillic homoglyph)
    fi = client.post("/api/lab/feature-inspect", json={"url": "https://vietc\u043embank.com.vn/login"})
    assert fi.status_code == 200
    fi_data = fi.get_json()
    assert len(fi_data["base_16"]) == 16
    assert len(fi_data["vn_8"]) == 8
    assert fi_data["anatomy"]["has_homoglyph"] is True
    assert len(fi_data["char_ngrams_preview"]) > 0

    # 5. Live sandbox training + job polling + sandbox predict + conformal sweep
    start_res = client.post(
        "/api/lab/train-sandbox",
        json={
            "model_type": "hybrid_vn_char_lr",
            "feature_set": "full_24",
            "split_strategy": "group_etld1",
            "C": 1.0,
            "alpha": 0.05,
        },
    )
    assert start_res.status_code == 200
    job_id = start_res.get_json()["job_id"]

    job_data = None
    for _ in range(80):
        poll_res = client.get(f"/api/lab/job/{job_id}")
        assert poll_res.status_code == 200
        job_data = poll_res.get_json()
        if job_data["status"] in ("done", "error"):
            break
        time.sleep(0.05)

    assert job_data is not None and job_data["status"] == "done"
    assert job_data["progress_pct"] == 100
    assert job_data["result"]["leaked_domains"] == 0
    assert len(job_data["result"]["histogram"]["benign_counts"]) == 20

    sb_pred = client.post(
        "/api/lab/sandbox-predict",
        json={"job_id": job_id, "url": "http://v1etcombank-login.xyz/xacminh"},
    )
    assert sb_pred.status_code == 200
    sb_pred_data = sb_pred.get_json()
    assert 0.0 <= sb_pred_data["sandbox"]["score"] <= 1.0
    assert sb_pred_data["production"] is not None

    sw = client.post("/api/lab/conformal-sweep", json={"alpha": 0.1, "job_id": job_id})
    assert sw.status_code == 200
    sw_data = sw.get_json()
    assert sw_data["conformal"]["alpha"] == 0.1
    assert 0.0 <= sw_data["conformal"]["tau_low"] <= sw_data["conformal"]["tau_high"] <= 1.0
