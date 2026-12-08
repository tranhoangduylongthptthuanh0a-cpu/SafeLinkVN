# SafeLink VN (v2.0) — Hệ thống phát hiện URL lừa đảo ngoại tuyến có giải thích tiếng Việt

**Đề tài:** SafeLink VN — Hệ thống hỗ trợ nhận diện nguy cơ lừa đảo của URL bằng đặc trưng chuỗi ngữ cảnh Việt Nam và học máy lai có khả năng giải thích bằng tiếng Việt.

**Trạng thái:** Đã đồng bộ cấu trúc thư mục chuẩn Flask (`templates/`, `static/`, `data/`, `scripts/`, `reports/`, `tests/`), tích hợp bộ dữ liệu mở có nguồn gốc minh bạch (`15.877` URL huấn luyện/kiểm định + `1.022` URL đánh giá độc lập ngữ cảnh Việt Nam), mô hình đã huấn luyện sẵn (`model.joblib`) và báo cáo đối chứng 8 mô hình theo kiểm định chéo 5-fold (`eTLD+1`). Có thể chạy trực tiếp Web Demo cục bộ ngay qua `app.py`.

---

## An toàn và phạm vi

- Ứng dụng chỉ đọc chuỗi URL dạng văn bản và trích xuất **24 đặc trưng hoàn toàn ngoại tuyến**. Không gửi yêu cầu HTTP/HTTPS, không phân giải DNS, không tải Public Suffix List qua mạng và không mở đường dẫn được nhập.
- Nhãn “nguy cơ thấp theo cấu trúc chuỗi” **không chứng minh** trang web an toàn tuyệt đối. Phân tích chỉ dựa trên URL (*URL-only*) không nhìn thấy nội dung trang, chuyển hướng, tuổi tên miền hay chứng chỉ SSL thực tế.
- Toàn bộ URL đầu vào không được ghi vào nhật ký; khi xuất báo cáo phân tích lỗi (`reports/error_analysis.csv`), URL được khử kích hoạt (`defang_url`, ví dụ `hxxps://...[.]...`).

---

## Cấu trúc thư mục

```text
SafeLinkVN/
  app.py                          Flask UI/API chạy cục bộ (DT / RF / Hybrid + XAI tiếng Việt)
  feature_extraction.py           24 đặc trưng URL + ngữ cảnh Việt Nam (100% offline)
  models.py                       RuleBasedURLClassifier, CharNgramURLClassifier, HybridURLClassifier
  prepare_dataset.py              Chuẩn hóa CSV, loại xung đột nhãn, khử trùng, SHA-256 & Shortcut Bias audit
  train_model.py                  5-fold StratifiedGroupKFold (eTLD+1), đối chứng 8 mô hình, Ablation, Surrogate, Stress Suite
  requirements.txt                Thư viện Python cần thiết
  scripts/
    collect_datasets.py           Thu thập & kiểm toán 3 bộ dữ liệu mở có nguồn gốc đầy đủ
  data/
    urls.csv                      15.877 URL (9.464 tên miền eTLD+1) dùng huấn luyện & 5-fold CV
    vn_eval.csv                   1.022 URL (700 tên miền eTLD+1) đánh giá độc lập ngữ cảnh VN (0 trùng miền với urls.csv)
    dataset_manifest.json         Nhật ký SHA-256, xung đột nhãn & Shortcut Bias của data/urls.csv
    vn_eval_manifest.json         Nhật ký SHA-256 & Shortcut Bias của data/vn_eval.csv
    urls_template.csv             Mẫu CSV 4 cột tiêu chuẩn
    PROVENANCE.md                 Hồ sơ nguồn gốc, giấy phép, DOI, SHA-256 và quy tắc xử lý dữ liệu
  model.joblib                    Gói mô hình v2.0 đã huấn luyện sẵn (6,8 MB)
  reports/
    latest_evaluation.json        Kết quả đối chứng 8 mô hình, Ablation, Surrogate, vn_eval & Stress Suite
    decision_tree_rules.txt       Luật phân nhánh tiếng Việt/kỹ thuật của Cây quyết định
    error_analysis.csv            Mẫu phân tích lỗi FP/FN đã defang an toàn
    figures/                      4 biểu đồ đánh giá (model_comparison, roc_pr_curves, confusion_matrix_comparison, ablation_vn_features)
  tests/
    test_safelink.py              6 ca kiểm thử tự động pytest trên fixture cô lập
  templates/index.html            Giao diện web tiếng Việt cục bộ
  static/style.css                Giao diện CSS cục bộ
```

---

## Nguồn dữ liệu & Kiểm toán minh bạch

Chi tiết SHA-256 từng tệp gốc và quy tắc xử lý được ghi đầy đủ trong [`data/PROVENANCE.md`](data/PROVENANCE.md).

| Nguồn | Tài liệu / Mã định danh | Giấy phép | Vai trò trong bộ dữ liệu |
| :--- | :--- | :--- | :--- |
| **Hannousse & Yahiouche (2021)** | *Engineering Applications of Artificial Intelligence* 104, 104347 (`arXiv:2010.12847`); Hugging Face `pirocheto/phishing-url` | **CC BY 4.0** | `11.426` URL quốc tế cân bằng (có sẵn giao thức & đường dẫn đầy đủ) vào `data/urls.csv` |
| **PhishVN v3.1.1 (NCSC Verified Core)** | *Data in Brief* 68 (2026) 113195 (`DOI: 10.1016/j.dib.2026.113195`); Mendeley Data (`DOI: 10.17632/b97hxbxtpd.5`) | **CC BY 4.0** | `4.152` URL VN cân bằng (từ `split=train`) vào `data/urls.csv`; `1.022` URL VN cân bằng (từ `split=val/test`) vào `data/vn_eval.csv` |
| **OpenPhish Community Feed** | `openphish/public_feed` (ảnh chụp `2026-12-08`) | Community Feed Attribution | `300` URL phishing mới vào `data/urls.csv` |

- **Khử rò rỉ theo tên miền (`eTLD+1`):** Giao điểm tập tên miền `eTLD+1` giữa `data/urls.csv` (`9.464` miền) và `data/vn_eval.csv` (`700` miền) bằng **`0`**.
- **Kiểm toán thiên lệch đường tắt (*Shortcut Bias*):** `data/urls.csv` có độ lệch `HTTPS = 7,97%`, `Path > 1 = 12,61%`; `data/vn_eval.csv` có độ lệch `HTTPS = 0,20%`, `Path > 1 = 0,19%` (đều dưới ngưỡng cảnh báo `30%`, `0` cảnh báo).

---

## Kết quả thực nghiệm thực tế (`reports/latest_evaluation.json`)

### 1. Kiểm định chéo 5-fold theo tên miền `eTLD+1` (`data/urls.csv` — 15.877 URL) và tập độc lập `vn_eval.csv` (1.022 URL)

| Mô hình | 5-Fold CV F1 (Phishing) | 5-Fold CV PR-AUC | 5-Fold CV ROC-AUC | Recall @ 5% FPR | VN-Eval F1 (`vn_eval.csv`) | VN-Eval PR-AUC |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `majority_baseline` | `0.6749` | `0.5094` | `0.5000` | `0.0000` | `0.6667` | `0.5000` |
| `rule_based_baseline` | `0.2094` | `0.6758` | `0.6633` | `0.3027` | `0.1275` | `0.5791` |
| `logistic_regression` | `0.7076` | `0.8322` | `0.8145` | `0.4297` | `0.7840` | `0.8755` |
| `decision_tree` | `0.7922` | `0.8329` | `0.8525` | `0.4563` | `0.8928` | `0.8904` |
| `random_forest` | `0.8373` | `0.9218` | `0.9188` | `0.6211` | `0.8755` | `0.9364` |
| `hist_gradient_boosting` | `0.8464` | `0.9290` | `0.9253` | `0.6493` | `0.8857` | `0.9508` |
| `char_ngram_lr` | `0.9018` | `0.9628` | `0.9627` | `0.7956` | `0.9142` | `0.9759` |
| **`hybrid_vn_char_lr` (Đề xuất)** | **`0.9099`** | **`0.9666`** | **`0.9679`** | **`0.8286`** | **`0.9329`** | **`0.9832`** |

### 2. Đóng góp đặc trưng Việt Nam, Cây giải thích thay thế & Kiểm thử ca biên
- **Ablation (16 $\rightarrow$ 24 đặc trưng Việt Nam):** Tăng `+0.0144` F1 (`+0.0424` Recall) trên `Decision Tree` và `+0.0084` F1 (`+0.0154` Recall) trên `Random Forest`.
- **Chưng cất Cây quyết định giải thích (*Surrogate Decision Tree*, `max_depth=5`):** Độ trung thực với `Hybrid` đạt `0.7722 ± 0.0298`.
- **Stress Suite (12 ca biên báo chí / giả mạo thương hiệu Việt / IDN / IP):** `hybrid_vn_char_lr` đạt **`11/12`** (cao hơn `decision_tree` `10/12`, `random_forest` `10/12`, `char_ngram_lr` `9/12`), phân biệt đúng bài báo `vnexpress.net/vietcombank-...` và phát hiện giả mạo `dichvucong-gov-vn.info`. Ca `portal.vietcombank.com.vn/login` vẫn được cảnh báo thận trọng do không dùng danh sách trắng cứng khi phân tích URL đơn lẻ.

![So sánh mô hình](reports/figures/model_comparison.png)

---

## Hướng dẫn cài đặt và sử dụng

### Bước 1: Tạo môi trường ảo và cài thư viện
- **Windows PowerShell:**
  ```powershell
  python -m venv .venv
  ./.venv/Scripts/python.exe -m pip install -r requirements.txt
  ```
- **macOS / Linux:**
  ```bash
  python3 -m venv .venv
  ./.venv/bin/python -m pip install -r requirements.txt
  ```

### Bước 2: Chạy ngay Web Demo cục bộ (với `model.joblib` đã huấn luyện sẵn)
- **Windows:** `./.venv/Scripts/python.exe app.py`
- **macOS / Linux:** `./.venv/bin/python app.py`
- Mở trình duyệt tại **`http://127.0.0.1:5000`**.

### Bước 3: Chạy kiểm thử tự động (`pytest`)
- **Windows:** `./.venv/Scripts/python.exe -m pytest -v tests/test_safelink.py`
- **macOS / Linux:** `./.venv/bin/python -m pytest -v tests/test_safelink.py`

### Bước 4: Tái lập quy trình thu thập dữ liệu & huấn luyện lại (tùy chọn)
> Cần cài thêm `pandas` và `pyarrow` nếu muốn tải mới và đọc lại tệp `.parquet` từ nguồn gốc Hannousse (2021).
```bash
python scripts/collect_datasets.py --download
python train_model.py --data data/urls.csv --vn-eval data/vn_eval.csv --model-out model.joblib --report-dir reports
```
