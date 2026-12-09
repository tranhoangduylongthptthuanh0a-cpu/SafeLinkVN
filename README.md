# SafeLink VN — Hệ thống phát hiện nguy cơ URL ngoại tuyến Zero-Blackbox có giải thích tiếng Việt

**Đề tài:** SafeLink VN — Hệ thống hỗ trợ nhận diện nguy cơ lừa đảo của URL bằng 24 đặc trưng chuỗi ngữ cảnh Việt Nam và mô hình học máy lai (*Hybrid VN + Char N-gram TF-IDF*), minh bạch toàn phần theo cơ chế **Zero-Blackbox XAI** bằng tiếng Việt.

**Trạng thái (v2.1):** Hoàn thiện đồng bộ mã nguồn cục bộ (`app.py`, `pipeline_lab.py`, `predict.py`, `docs/`, `extension/`), bộ dữ liệu mở có nguồn gốc minh bạch (`15.877` URL huấn luyện/kiểm định + `1.022` URL đánh giá độc lập ngữ cảnh Việt Nam), hiệu chuẩn **Split Conformal 95%**, đánh giá **Temporal Drift (`≤ 2022 → ≥ 2023`)**, bộ đối kháng **6/6 Adversarial Suite**, trang **Học cách tạo AI (Trực tiếp)** cho học sinh tại `/pipeline-lab`, và bộ kiểm thử tự động `pytest` (`7/7` đạt). Có thể chạy trực tiếp Web UI Zero-Blackbox cục bộ tại `http://127.0.0.1:5000`.

---

## Kiến trúc Zero-Blackbox & Tính năng chính

1. **Giải phẫu cấu trúc URL trực quan & chống Homoglyph Cyrillic/Greek (`inspect_url_anatomy`):**
   - Tách chuỗi URL thành từng phân đoạn có mã màu (`Giao thức` · `Userinfo @` · `Miền con` · **`Tên miền gốc eTLD+1`** · `Cổng` · `Đường dẫn` · `Truy vấn`).
   - Nhận diện ký tự đồng dạng Cyrillic/Greek (ví dụ `vietcоmbank.com.vn` dùng chữ `'о'` Nga) kèm cảnh báo **Homoglyph** và giải mã **Punycode ASCII** (`xn--...`); đồng thời phân tách từ khóa cổng ngân hàng HTTPS hợp lệ khỏi từ khóa lừa đảo để không phạt nhầm đường dẫn đăng nhập chính thức.
2. **Minh bạch toán học 100% — Zero-Blackbox & Split Conformal 95% (`explain_zero_blackbox`):**
   - Hiển thị trực tiếp phương trình cộng dồn log-odds của mô hình lai:
     `Điểm gốc (b) + Tổng 24 đặc trưng VN + Tổng Char N-gram = logit z → σ(z) = Xác suất (%)`
     với sai số khôi phục số học thực tế `~10⁻¹⁸` (`< 10⁻⁶`).
   - Áp dụng **Class-Conditional Split Conformal Calibration (`α = 0,05`)**: đặt ngưỡng **An toàn** (`τ_low = 0,3695`), ngưỡng **Nguy cơ cao** (`τ_high = 0,6770`) và vùng **Bất định (`Abstain`)** ở giữa (độ phủ quyết định `89,3%`, đạt **`F1 = 0,9442`**, `Precision = 0,9452` trên các ca đã kết luận).
3. **Xử lý trung thực liên kết rút gọn (`26` tên miền gốc + `2` host riêng `s.shopee.vn`, `shope.ee`):**
   - Tách riêng trạng thái **`CẦN KIỂM TRA THÊM` (`MEDIUM`) — Link rút gọn bị che tên miền đích** kèm gợi ý tự kiểm tra đích (thêm `+` sau link `bit.ly/...+`, dùng `unshorten.it` / `checkshorturl.com`), tránh báo nhầm `HIGH` mọi link rút gọn sạch; chỉ gắn **`HIGH`** nếu phần đuôi URL rút gọn chứa từ khóa lừa đảo/mạo danh rõ ràng.
4. **5 chế độ làm việc + Phòng Lab Học Quy trình AI (`/pipeline-lab`):**
   - **Phân tích 1 URL · Quét tin nhắn SMS/Zalo · Quét mã QR ngoại tuyến (Quishing via `BarcodeDetector`) · Phân tích nhiều URL · Minh bạch Mô hình & Đối chứng** (`Conformal`, `Temporal Drift`, `Adversarial Suite`, 4 biểu đồ PNG).
   - **Trang `/pipeline-lab` (Học cách tạo AI trực tiếp):** Giao diện trực quan 6 bước dành cho học sinh THPT (mô phỏng chia tách chống rò rỉ, giải phẫu link tức thì khi gõ, tự dạy AI trực tiếp trên máy và kéo thanh trượt Conformal 3 vùng).
   - **Tiện ích trình duyệt ngoại tuyến (`extension/`):** Chuẩn Chrome/Edge/Cốc Cốc Manifest V3 (`permissions: []`), kiểm tra liên kết khi rê chuột ngay trong trình duyệt mà không gửi bất kỳ yêu cầu mạng nào.

---

## An toàn và phạm vi

- **100% ngoại tuyến trong mã nguồn lõi:** Kiểm toán AST trên toàn bộ `7` mô-đun Python lõi (`app.py`, `pipeline_lab.py`, `predict.py`, `feature_extraction.py`, `models.py`, `prepare_dataset.py`, `train_model.py`) xác nhận **`0` import mạng**. Hệ thống không gửi yêu cầu HTTP/HTTPS, không phân giải DNS, không tải Public Suffix List qua mạng và không truy cập trang đích. Tiện ích trình duyệt (`extension/manifest.json`) dùng `permissions: []`.
- **Giới hạn phân tích *URL-only*:** Nhãn “nguy cơ thấp theo cấu trúc chuỗi” **không chứng minh** trang web an toàn tuyệt đối vì phân tích chuỗi không nhìn thấy nội dung trang, chuyển hướng, tuổi tên miền hay chứng chỉ SSL thực tế.
- **Bảo vệ dữ liệu đầu vào:** URL nhập vào không bị ghi log ứng dụng; các mẫu lỗi trong `reports/error_analysis.csv` đều được khử kích hoạt (`defang_url`, ví dụ `hxxps://...[.]...`).

---

## Cấu trúc thư mục

```text
SafeLinkVN/
├── app.py                              Flask UI/API cục bộ (5 tab phân tích + blueprint Phòng Lab)
├── pipeline_lab.py                     Blueprint Phòng Lab Học Quy trình AI 6 bước trực tiếp (0 import mạng)
├── predict.py                          CLI chạy mô hình độc lập ngoại tuyến (không cần Flask)
├── feature_extraction.py               24 đặc trưng URL + ngữ cảnh VN, chống Homoglyph Cyrillic/Greek & giải phẫu URL
├── models.py                           RuleBasedURLClassifier, CharNgramURLClassifier, HybridURLClassifier (+ explain_zero_blackbox)
├── prepare_dataset.py                  Chuẩn hóa CSV, loại xung đột nhãn, khử trùng lặp, SHA-256 & Shortcut Bias audit
├── train_model.py                      Huấn luyện & đối chứng 8 mô hình, Split Conformal, Temporal Drift & Adversarial Suite
├── model.joblib                        Gói mô hình v2.1 đã huấn luyện sẵn (DT, Surrogate Tree, RF, Hybrid VN+Char, Conformal)
├── requirements.txt                    Danh sách thư viện Python cần thiết
├── Dockerfile                          Đóng gói container chạy Web UI + model.joblib (cổng 7860)
├── README.md                           Tài liệu tổng quan, cấu trúc, kết quả thực nghiệm & hướng dẫn chạy
├── research_log_template.md            Mẫu nhật ký thực nghiệm nghiên cứu
├── ai_use_template.md                  Mẫu kê khai sử dụng công cụ hỗ trợ nghiên cứu
├── templates/
│   ├── index.html                      Giao diện Web tiếng Việt 5 tab (Zero-Blackbox XAI, QR Quishing & Đối chứng)
│   └── pipeline_lab.html               Phòng Lab Học Quy trình AI 6 bước trực quan, trực tiếp cho học sinh THPT
├── static/
│   ├── style.css                       Định dạng giao diện Web cục bộ (không phụ thuộc CDN ngoài)
│   └── lab.css                         Định dạng sạch, thoáng cho Phòng Lab Học Quy trình AI
├── extension/                          Tiện ích Chrome/Edge/Cốc Cốc Manifest V3 ngoại tuyến (permissions: [])
│   ├── manifest.json                   Cấu hình tiện ích không yêu cầu quyền mạng hay quyền đọc lịch sử
│   ├── popup.html / popup.css / popup.js Hộp kiểm tra URL nhanh ngoại tuyến
│   ├── content.js                      Huy hiệu cảnh báo khi rê chuột qua liên kết
│   ├── safelink_engine.js              Bản đồng bộ bộ suy luận JavaScript
│   └── model_weights.json              Bản đồng bộ trọng số gọn 81,0 KB
├── docs/                               Bản Web tĩnh xuất trọng số chạy độc lập 100% trong trình duyệt
│   ├── index.html                      Giao diện Web tĩnh client-side
│   ├── safelink_engine.js              Bộ suy luận 24 đặc trưng & Char N-gram bằng JavaScript
│   ├── model_weights.json              Trọng số Hybrid, Surrogate Tree & Conformal xuất từ model.joblib
│   └── style.css                       CSS cho bản Web tĩnh
├── scripts/
│   ├── collect_datasets.py             Thu thập, kiểm toán & tách rò rỉ tên miền cho 3 bộ dữ liệu mở
│   └── export_web_model.py             Xuất trọng số sang docs/model_weights.json & đồng bộ vào extension/
├── data/
│   ├── urls.csv                        15.877 URL (9.464 tên miền eTLD+1) dùng huấn luyện & 5-fold CV
│   ├── vn_eval.csv                     1.022 URL (700 tên miền eTLD+1) đánh giá độc lập ngữ cảnh VN (0 trùng miền với urls.csv)
│   ├── dataset_manifest.json           Nhật ký SHA-256, xung đột nhãn & Shortcut Bias của data/urls.csv
│   ├── vn_eval_manifest.json           Nhật ký SHA-256 & Shortcut Bias của data/vn_eval.csv
│   ├── urls_template.csv               Mẫu CSV 4 cột tiêu chuẩn (url,label,source,source_date)
│   └── PROVENANCE.md                   Hồ sơ nguồn gốc, giấy phép, DOI, SHA-256 & quy tắc lọc dữ liệu
├── reports/
│   ├── latest_evaluation.json          Toàn văn kết quả CV, Ablation, Conformal, Temporal Drift, Stress & Adversarial Suite
│   ├── decision_tree_rules.txt         Luật phân nhánh dạng văn bản của Cây quyết định
│   ├── error_analysis.csv              Mẫu phân tích lỗi FP/FN đã defang an toàn
│   └── figures/                        4 biểu đồ PNG thực nghiệm:
│       ├── model_comparison.png        So sánh 8 mô hình (5-fold CV theo eTLD+1)
│       ├── roc_pr_curves.png           Đường cong ROC và Precision-Recall (Out-of-Fold)
│       ├── ablation_vn_features.png    Đóng góp nhóm 24 đặc trưng Việt Nam (Ablation 16 → 24)
│       └── confusion_matrix_comparison.png Ma trận nhầm lẫn trên các mô hình chính
└── tests/
    └── test_safelink.py                Bộ kiểm thử tự động pytest (7 nhóm kiểm thử đơn vị & tích hợp)
```

---

## Giao diện & API cục bộ (`app.py`)

| Tuyến đường (Endpoint) | Phương thức | Chức năng |
| :--- | :---: | :--- |
| `/` | `GET` | Giao diện Web 5 tab (`templates/index.html`) |
| `/pipeline-lab` | `GET` | Giao diện Phòng Lab Học Quy trình AI 6 bước trực quan, trực tiếp (`templates/pipeline_lab.html`) |
| `/api/lab/*` | `GET/POST` | API cục bộ cho mô phỏng chia rò rỉ, giải phẫu tức thì, huấn luyện Sandbox & quét Conformal |
| `/model-info` | `GET` | Thông số bộ dữ liệu, số đặc trưng và tóm tắt hiệu năng 5-fold CV |
| `/analyze` | `POST` | Phân tích 1 URL: trả về điểm DT/Surrogate/RF/Hybrid, giải phẫu URL, phương trình Zero-Blackbox, bảng 24 đặc trưng và dấu hiệu |
| `/analyze-batch` | `POST` | Phân tích hàng loạt tối đa 20 URL |
| `/analyze-message` | `POST` | Bóc tách tự động tối đa 20 URL từ đoạn tin nhắn SMS/Zalo thô (≤ 8.000 ký tự) và phân tích toàn bộ |
| `/evaluation-report` | `GET` | Trả về `reports/latest_evaluation.json` cùng danh sách biểu đồ PNG sẵn có |
| `/reports/figures/<filename>` | `GET` | Phục vụ an toàn 4 tệp PNG trong `ALLOWED_FIGURES` (chặn mọi đường dẫn ngoài danh sách) |

---

## Nguồn dữ liệu & Kiểm toán minh bạch

Chi tiết SHA-256 từng tệp gốc và quy tắc chuẩn hóa được ghi đầy đủ trong [`data/PROVENANCE.md`](data/PROVENANCE.md).

| Nguồn | Tài liệu / Mã định danh | Giấy phép | Vai trò trong bộ dữ liệu |
| :--- | :--- | :--- | :--- |
| **Hannousse & Yahiouche (2021)** | *Engineering Applications of Artificial Intelligence* 104, 104347 (`arXiv:2010.12847`); Hugging Face `pirocheto/phishing-url` | **CC BY 4.0** | `11.426` URL quốc tế cân bằng (đủ giao thức & đường dẫn thực) vào `data/urls.csv` |
| **PhishVN v3.1.1 (NCSC Verified Core)** | *Data in Brief* 68 (2026) 113195 (`DOI: 10.1016/j.dib.2026.113195`); Mendeley Data (`DOI: 10.17632/b97hxbxtpd.5`) | **CC BY 4.0** | `4.152` URL VN cân bằng (`split=train`) vào `data/urls.csv`; `1.022` URL VN cân bằng (`split=val/test`) vào `data/vn_eval.csv` |
| **OpenPhish Community Feed** | `openphish/public_feed` (ảnh chụp `2026-12-08`) | Community Feed Attribution | `300` URL phishing mới vào `data/urls.csv` |

- **Khử rò rỉ theo tên miền (`eTLD+1`):** Giao điểm tập tên miền `eTLD+1` giữa `data/urls.csv` (`9.464` miền) và `data/vn_eval.csv` (`700` miền) bằng **`0`**.
- **Kiểm toán thiên lệch đường tắt (*Shortcut Bias*):** `data/urls.csv` có độ lệch `HTTPS = 7,97%`, `Path > 1 = 12,61%`; `data/vn_eval.csv` có độ lệch `HTTPS = 0,20%`, `Path > 1 = 0,19%` (`0` cảnh báo).

---

## Kết quả thực nghiệm thực tế (`reports/latest_evaluation.json`)

### 1. Kiểm định chéo 5-fold theo tên miền `eTLD+1` (`data/urls.csv` — 15.877 URL) và tập độc lập `vn_eval.csv` (1.022 URL)

| Mô hình | 5-Fold CV F1 (Phishing) | 5-Fold CV PR-AUC | 5-Fold CV ROC-AUC | Recall @ 5% FPR | VN-Eval F1 (`vn_eval.csv`) | VN-Eval PR-AUC |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `majority_baseline` | `0.6749` | `0.5094` | `0.5000` | `0.0000` | `0.6667` | `0.5000` |
| `rule_based_baseline` | `0.2094` | `0.6783` | `0.6651` | `0.3027` | `0.1275` | `0.5791` |
| `logistic_regression` | `0.7076` | `0.8322` | `0.8145` | `0.4296` | `0.7840` | `0.8755` |
| `decision_tree` | `0.7920` | `0.8328` | `0.8524` | `0.4559` | `0.8928` | `0.8904` |
| `random_forest` | `0.8386` | `0.9221` | `0.9189` | `0.6267` | `0.8755` | `0.9364` |
| `hist_gradient_boosting` | `0.8437` | `0.9287` | `0.9248` | `0.6577` | `0.8857` | `0.9508` |
| `char_ngram_lr` | `0.9018` | `0.9628` | `0.9627` | `0.7956` | `0.9142` | `0.9759` |
| **`hybrid_vn_char_lr` (Đề xuất)** | **`0.9097`** | **`0.9667`** | **`0.9679`** | **`0.8294`** | **`0.9329`** | **`0.9831`** |

### 2. Đóng góp đặc trưng Việt Nam, Cây giải thích thay thế & Kiểm thử ca biên
- **Ablation (16 → 24 đặc trưng Việt Nam):** Tăng `+0.0142` F1 trên `Decision Tree` và `+0.0097` F1 trên `Random Forest`.
- **Chưng cất Cây quyết định giải thích (*Surrogate Decision Tree*, `max_depth=5`):** Độ trung thực với `Hybrid` đạt `0.7728 ± 0.0308`.
- **Tập kiểm thử độc lập `vn_eval.csv` (1.022 URL, `0` trùng miền `eTLD+1`):** `hybrid_vn_char_lr` đạt `Precision = 0.9704`, `Recall = 0.8982`, `F1 = 0.9329`, `ROC-AUC = 0.9846` (ma trận nhầm lẫn `[TN=497, FP=14; FN=52, TP=459]`).
- **Stress Suite & Adversarial Suite:** `hybrid_vn_char_lr` đạt **`11/12`** trên *Stress Suite* và **`6/6`** trên *Adversarial Suite* (chặn được tấn công Homoglyph Cyrillic `'о'`/`'і'`, chèn đường dẫn báo chí, subdomain giả và `@` userinfo masking — trong khi cả 3 mô hình baseline đều lọt ca `dіchvucong.gov.vn/hoso` dùng chữ `'і'` Nga). Với `portal.vietcombank.com.vn/login`, việc tách từ khóa `"login"` khỏi cổng ngân hàng HTTPS hợp lệ đã giảm xác suất cảnh báo từ `93,8%` xuống `73,06%` mà không dùng danh sách trắng cứng.
- **Trượt thời gian (*Temporal Drift*, học `≤ 2022` trên `13.836` URL → thi `≥ 2023` trên `2.689` URL / `1.645` miền chưa từng thấy):** `hybrid_vn_char_lr` dẫn đầu với **`F1 = 0,8343`**, **`PR-AUC = 0,8873`**, **`ROC-AUC = 0,9577`** (vượt xa `char_ngram_lr` `0,8137`, `random_forest` `0,6482`, `decision_tree` `0,4977`).
- **Hiệu chuẩn Split Conformal 95% (`α = 0,05`):** `τ_low = 0,3695`, `τ_high = 0,6770`, độ phủ quyết định `89,3%` (nhường `10,7%` sang *Abstain*), đạt **`F1 = 0,9442`** (`Precision = 0,9452`, `FPR = 5,50%`, `FNR = 5,68%`) trên các ca đã kết luận.

![So sánh mô hình](reports/figures/model_comparison.png)

---

## Hướng dẫn cài đặt & chạy cho học sinh (Windows / macOS)

### Bước 1: Cài Python (nhớ chọn PATH trên Windows) & mở thư mục dự án
- Tải **Python 3.11 hoặc 3.12** tại `python.org` (Windows: **bắt buộc tick ô `Add python.exe to PATH`** ở màn hình đầu trước khi bấm *Install Now*).
- Tải hoặc clone mã nguồn dự án và mở **Windows PowerShell** bên trong thư mục `SafeLinkVN`:
  ```powershell
  python -m venv .venv
  ./.venv/Scripts/python.exe -m pip install -r requirements.txt
  ```
- **macOS / Linux:**
  ```bash
  python3 -m venv .venv
  ./.venv/bin/python -m pip install -r requirements.txt
  ```

### Bước 2: Chạy Web Demo, Phòng Lab Học Quy trình AI & Tiện ích trình duyệt
- **Chạy Web Demo cục bộ (đã có sẵn `model.joblib`):**
  - **Windows:** `./.venv/Scripts/python.exe app.py`
  - **macOS / Linux:** `./.venv/bin/python app.py`
  - Mở trình duyệt vào **`http://127.0.0.1:5000`** (Công cụ kiểm tra URL / SMS / QR) và **`http://127.0.0.1:5000/pipeline-lab`** (Phòng Lab 6 bước học cách tạo AI trực tiếp).
- **Cài Tiện ích trình duyệt ngoại tuyến (Chrome / Microsoft Edge / Cốc Cốc):**
  1. Mở `chrome://extensions` (hoặc `edge://extensions`).
  2. Bật nút **Developer mode** (Chế độ dành cho nhà phát triển).
  3. Bấm **Load unpacked** (Tải tiện ích đã giải nén) → chọn thư mục **`SafeLinkVN/extension`**.
- **Chạy suy luận độc lập trên dòng lệnh (không cần mở Web server):**
  ```bash
  ./.venv/bin/python predict.py "https://dichvucong.gov.vn/p/home/dvc-trang-chu.html" "https://bit.ly/3xAbCdE" "http://v1etcombank-login.xyz/xacminh"
  ```
- **Chạy qua Docker (cổng `7860`):**
  ```bash
  docker build -t safelink-vn . && docker run -p 7860:7860 safelink-vn
  ```

### Bước 3: Chạy kiểm thử tự động (`pytest`)
- **Windows:** `./.venv/Scripts/python.exe -m pytest -v tests/test_safelink.py`
- **macOS / Linux:** `./.venv/bin/python -m pytest -v tests/test_safelink.py`

### Bước 4: Tái lập quy trình dữ liệu, huấn luyện & xuất trọng số Web tĩnh (tùy chọn)
> Cần cài thêm `pandas` và `pyarrow` nếu tải mới và đọc lại tệp `.parquet` từ nguồn gốc Hannousse (2021).
```bash
python scripts/collect_datasets.py --download
python train_model.py --data data/urls.csv --vn-eval data/vn_eval.csv --model-out model.joblib --report-dir reports
python scripts/export_web_model.py
```
