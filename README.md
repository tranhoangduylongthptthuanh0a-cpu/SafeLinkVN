# SafeLink VN — Hệ thống hỗ trợ nhận diện nguy cơ lừa đảo của URL ngoại tuyến

**Đề tài:** SafeLink VN — Hệ thống hỗ trợ nhận diện nguy cơ lừa đảo của URL bằng đặc trưng chuỗi và học máy, giải thích kết quả bằng tiếng Việt.

**Trạng thái:** Hoàn thiện đồng bộ mã nguồn (`app.py`, `predict.py`, `docs/`, `extension/`), bộ dữ liệu mở có nguồn gốc minh bạch (`15.877` URL huấn luyện và đánh giá + `1.022` URL đánh giá độc lập ngữ cảnh Việt Nam), mô hình kết hợp `24` đặc trưng cấu trúc với cụm `3–5` ký tự (`81,0 KB`), cây quyết định năm tầng giải thích tiếng Việt, cảnh báo ba mức (`0,3695` và `0,6770`), cùng `6/6` kiểm thử tự động `pytest`.

---

## Tính năng chính

1. **Phân tích cấu trúc URL ngoại tuyến & chống giả mạo ký tự:**
   - Tách riêng từng thành phần URL (`Giao thức`, `Userinfo @`, `Miền con`, **`Tên miền gốc`**, `Cổng`, `Đường dẫn`, `Truy vấn`) theo Danh sách hậu tố công cộng của Mozilla Foundation.
   - Nhận diện các thủ đoạn giả mạo phổ biến tại Việt Nam: thay chữ số gần giống (`1→i`, `0→o`), ký tự đồng hình Cyrillic/Greek (ví dụ `vietcоmbank.com.vn`), tên miền quốc tế hóa IDN, mạo danh `.gov.vn`/`.edu.vn`, che địa chỉ đích bằng `@`, đồng thời hạn chế báo nhầm trên các bài báo chính thống.
2. **Giải thích minh bạch bằng tiếng Việt & cảnh báo ba mức:**
   - Mô hình Hồi quy Logistic cộng dồn trọng số từ 24 đặc trưng cấu trúc (16 đặc trưng cú pháp cơ bản, 6 đặc trưng ngữ cảnh Việt Nam, 2 đặc trưng độ ngẫu nhiên ký tự) và 3.000 cụm 3–5 ký tự (TF-IDF) để chỉ rõ dấu hiệu làm tăng hay giảm rủi ro.
   - Song song huấn luyện **cây quyết định năm tầng giải thích** (`57` nút, `29` lá, độ trùng khớp `77,28% ± 3,08%`) để xuất tối đa năm câu điều kiện *Nếu – Thì* dễ đọc; khi hai cách giải thích khác nhau, bảng điểm trực tiếp của mô hình Hồi quy Logistic luôn là căn cứ chính.
   - Hai ngưỡng xác suất **`0,3695`** và **`0,6770`** chia ba mức cảnh báo: **An toàn** (`≤ 36,95%`), **Cần kiểm tra thêm** (vùng lưỡng lự) và **Nguy cơ cao** (`≥ 67,70%`).
3. **Xử lý thận trọng liên kết rút gọn (`26` tên miền gốc + `s.shopee.vn`, `shope.ee`):**
   - Link rút gọn không bị kết luận an toàn tuyệt đối mà được gắn mức **Cần kiểm tra thêm** kèm hướng dẫn tự xem trước tên miền đích thật.
4. **Website ngoại tuyến 5 chức năng & tiện ích trình duyệt:**
   - **Kiểm tra 1 URL · Quét tin nhắn SMS/Zalo · Đọc mã QR ngoại tuyến · Kiểm tra danh sách (≤ 20 URL) · Bảng đối chứng số liệu.**
   - **`docs/index.html`** nạp trực tiếp `docs/offline_data.js` nên mở thẳng bằng trình duyệt (`file://`) hay qua web tĩnh đều chạy ngoại tuyến 100% dưới `1 ms/URL`.
   - **`extension/`**: tiện ích mở rộng Chrome/Edge/Cốc Cốc không yêu cầu quyền truy cập mạng (`permissions: []`).

---

## An toàn và giới hạn phạm vi

- **Hoàn toàn ngoại tuyến trong mã nguồn lõi:** Không gửi yêu cầu HTTP/HTTPS, không phân giải DNS, không tải danh sách hậu tố qua mạng và không mở trang đích.
- **Bốn giới hạn bản chất của phân tích chỉ từ chuỗi URL:**
  1. Trang giả mạo dựng trên nền tảng biểu mẫu hoặc lưu trữ hợp pháp vẫn mang tên miền gốc hợp lệ.
  2. Website chính thống bị chiếm quyền vẫn giữ nguyên danh tiếng tên miền gốc.
  3. Tên miền mới đăng ký có cấu trúc trung tính kèm HTTPS chưa bộc lộ bất thường ký tự.
  4. Đường dẫn rút gọn ẩn địa chỉ đích cần người dùng xem trước và tự đối chiếu.
- **Bảo vệ dữ liệu:** URL đầu vào không bị ghi log; các mẫu lỗi trong `reports/error_analysis.csv` đều đã vô hiệu hóa (`defang_url`).

---

## Cấu trúc thư mục

```text
SafeLinkVN/
├── app.py                              Flask UI/API cục bộ (5 chức năng ngoại tuyến)
├── predict.py                          CLI chạy suy luận độc lập (không cần Flask)
├── feature_extraction.py               24 đặc trưng URL, tách hậu tố .vn, chống giả mạo ký tự & giải phẫu URL
├── models.py                           RuleBased, CharNgram và HybridURLClassifier
├── prepare_dataset.py                  Chuẩn hóa CSV, lọc xung đột nhãn, khử trùng lặp & kiểm tra cân bằng HTTPS
├── train_model.py                      Huấn luyện, đánh giá chéo 5 phần tách miền, tạo 4 biểu đồ tiếng Việt
├── model.joblib                        Gói mô hình đã huấn luyện sẵn
├── requirements.txt                    Danh sách thư viện Python
├── Dockerfile                          Đóng gói container chạy Web UI (cổng 7860)
├── README.md                           Tài liệu tổng quan và hướng dẫn sử dụng
├── templates/index.html                Giao diện Web cục bộ (Flask)
├── static/style.css                    Định dạng giao diện cục bộ (không CDN ngoài)
├── extension/                          Tiện ích Chrome/Edge/Cốc Cốc chạy ngoại tuyến (permissions: [])
│   ├── manifest.json                   Cấu hình tiện ích
│   ├── popup.html / popup.css / popup.js
│   ├── content.js
│   ├── safelink_engine.js              Đồng bộ từ docs/safelink_engine.js
│   └── model_weights.json              Đồng bộ trọng số 81,0 KB
├── docs/                               Bản Web tĩnh chạy 100% trong trình duyệt (kể cả mở file://)
│   ├── index.html                      Giao diện Web tĩnh 5 chức năng
│   ├── safelink_engine.js              Bộ suy luận JavaScript
│   ├── model_weights.json              Trọng số mô hình 81,0 KB
│   ├── evaluation_report.json          Số liệu đánh giá đã làm sạch đường dẫn
│   ├── offline_data.js                 Gói dữ liệu cục bộ cho chế độ mở trực tiếp file://
│   ├── style.css                       Đồng bộ từ static/style.css
│   └── figures/                        4 biểu đồ PNG tiếng Việt đồng bộ từ reports/figures/
├── scripts/
│   ├── collect_datasets.py             Thu thập và tách rò rỉ dữ liệu mở
│   └── export_web_model.py             Xuất trọng số sang docs/ và đồng bộ extension/
├── data/
│   ├── urls.csv                        15.877 URL (9.464 tên miền gốc) huấn luyện & đánh giá chéo
│   ├── vn_eval.csv                     1.022 URL (700 tên miền gốc) tập độc lập Việt Nam (0 trùng miền)
│   ├── dataset_manifest.json           Nhật ký nguồn gốc & SHA-256 của urls.csv
│   ├── vn_eval_manifest.json           Nhật ký nguồn gốc & SHA-256 của vn_eval.csv
│   ├── urls_template.csv               Mẫu CSV 4 cột (url,label,source,source_date)
│   └── PROVENANCE.md                   Hồ sơ nguồn gốc, giấy phép và quy tắc làm sạch
├── reports/
│   ├── latest_evaluation.json          Kết quả đánh giá đầy đủ (đường dẫn tương đối)
│   ├── decision_tree_rules.txt         Luật phân nhánh cây quyết định
│   ├── error_analysis.csv              Mẫu lỗi FP/FN đã vô hiệu hóa URL
│   └── figures/                        4 biểu đồ PNG tiếng Việt
└── tests/
    └── test_safelink.py                6 kiểm thử đơn vị & tích hợp (pytest)
```

---

## Nguồn dữ liệu mở

Chi tiết mã băm `SHA-256` từng tệp gốc và quy tắc chuẩn hóa được lưu tại [`data/PROVENANCE.md`](data/PROVENANCE.md).

- **Hannousse & Yahiouche (2021)** — *Engineering Applications of Artificial Intelligence*, 104, 104347 (`https://doi.org/10.1016/j.engappai.2021.104347`, giấy phép CC BY 4.0): `11.426` URL vào `data/urls.csv`.
- **PhishVN v3.1.1 — Vu (2026)** — *Data in Brief*, 68, 113195 (`https://doi.org/10.1016/j.dib.2026.113195`, giấy phép CC BY 4.0): `4.152` URL đã xác minh vào `data/urls.csv` và `1.022` URL độc lập vào `data/vn_eval.csv`.
- **OpenPhish Community Feed** (`https://openphish.com/`): `300` URL lừa đảo mới vào `data/urls.csv`.

Sau khi loại `1` URL trùng lặp, tập `data/urls.csv` gồm **`15.877` URL** thuộc `9.464` tên miền gốc (`7.790` an toàn, `8.087` lừa đảo; chênh lệch HTTPS `7,97%`). Giao điểm tên miền gốc giữa `urls.csv` và `vn_eval.csv` bằng **`0`**.

---

## Kết quả đánh giá chính (`reports/latest_evaluation.json`)

### 1. Đối chứng 8 mô hình (trung bình đánh giá chéo 5 phần tách theo tên miền gốc)

| Mô hình | Precision | Recall | F1 (± SD) | Recall (FPR = 5%) |
| :--- | :---: | :---: | :---: | :---: |
| Mô hình cơ sở theo lớp đa số | `50,94%` | `100,00%` | `67,49% ± 0,01%` | `0,00%` |
| Bộ quy tắc thủ công | `96,28%` | `12,29%` | `20,94% ± 12,25%` | `30,27%` |
| Hồi quy Logistic, 24 đặc trưng | `75,32%` | `66,84%` | `70,76% ± 2,15%` | `42,96%` |
| Cây quyết định, 24 đặc trưng | `76,29%` | `82,61%` | `79,20% ± 2,15%` | `45,59%` |
| Rừng ngẫu nhiên, 24 đặc trưng | `84,63%` | `83,15%` | `83,86% ± 2,82%` | `62,67%` |
| Tăng cường độ dốc, 24 đặc trưng | `85,51%` | `83,32%` | `84,37% ± 2,33%` | `65,77%` |
| Mô hình cụm ký tự | `89,79%` | `90,61%` | `90,18% ± 1,65%` | `79,56%` |
| **Mô hình kết hợp đề xuất** | **`90,85%`** | **`91,11%`** | **`90,97% ± 1,93%`** | **`82,94%`** |

### 2. Đánh giá mở rộng và kiểm thử tình huống
- **Đóng góp 8 đặc trưng mở rộng (16 → 24):** Cây quyết định tăng `F1` từ `77,78%` lên `79,20%` (`+1,42` điểm phần trăm); Rừng ngẫu nhiên tăng từ `82,89%` lên `83,86%` (`+0,97` điểm phần trăm).
- **Cây quyết định năm tầng giải thích:** Độ trùng khớp với mô hình kết hợp đạt `77,28% ± 3,08%`.
- **Cảnh báo ba mức (`0,3695` – `0,6770`):** Trên `89,3%` ca kết luận dứt khoát (tách `10,7%` vùng ranh giới), `F1` nâng lên **`94,42%`** (`Precision = 94,52%`, báo nhầm `5,50%`).
- **Tập độc lập Việt Nam (`1.022` URL, `700` miền):** `F1 = 93,29%`, `Precision = 97,04%`, `Recall = 89,82%` (báo nhầm `14/511` URL an toàn).
- **Đánh giá theo mốc thời gian (`13.836` URL `≤ 2022` → `2.689` URL `≥ 2023` sau lọc `374` URL trùng miền):** Mô hình kết hợp giữ `F1 = 83,43%`, vượt mô hình cụm ký tự (`81,37%`), Rừng ngẫu nhiên (`64,82%`) và Cây quyết định (`49,77%`).
- **18 kịch bản tự thiết kế:** Đạt **`11/12`** tình huống biên và **`6/6`** tình huống giả mạo tinh vi (ca duy nhất báo nhầm là `portal.vietcombank.com.vn/login` với xác suất `73,1%` do không dùng danh sách trắng cứng cho tên miền phụ).

![So sánh hiệu năng tám mô hình](reports/figures/model_comparison.png)

---

## Hướng dẫn chạy cục bộ

### 1. Mở nhanh bản Web tĩnh (không cần cài Python)
Mở trực tiếp tệp **`docs/index.html`** bằng Chrome, Edge hoặc Cốc Cốc.

### 2. Chạy Web Flask cục bộ & kiểm thử tự động
```bash
# macOS / Linux
python3 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt
./.venv/bin/python app.py        # mở http://127.0.0.1:5000
./.venv/bin/pytest -q tests/test_safelink.py
```

```powershell
# Windows (PowerShell)
python -m venv .venv
./.venv/Scripts/python.exe -m pip install -r requirements.txt
./.venv/Scripts/python.exe app.py
./.venv/Scripts/python.exe -m pytest -v tests/test_safelink.py
```

### 3. Cài tiện ích trình duyệt ngoại tuyến
1. Mở `chrome://extensions` (hoặc `edge://extensions`).
2. Bật **Developer mode**.
3. Chọn **Load unpacked** → trỏ tới thư mục **`SafeLinkVN/extension`**.

### 4. Tái lập huấn luyện & xuất trọng số Web/Extension (tùy chọn)
```bash
python train_model.py --data data/urls.csv --vn-eval data/vn_eval.csv --model-out model.joblib --report-dir reports
python scripts/export_web_model.py
```
