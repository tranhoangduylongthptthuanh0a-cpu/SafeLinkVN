# Hồ sơ Nguồn gốc & Minh bạch Dữ liệu (`data/PROVENANCE.md`)

Tài liệu này ghi nhận đầy đủ nguồn gốc, giấy phép sử dụng, mã băm kiểm chứng (`SHA-256`), quy tắc tiền xử lý và kiểm toán thiên lệch (*Shortcut Bias*) cho hai bộ dữ liệu công khai của **SafeLink VN**:
- **`data/urls.csv`** (`15.877` URL duy nhất; `9.464` tên miền đăng ký `eTLD+1`; `SHA-256: 973ab375ac60b7b1d2e3967f58dda71f295564fbe304650deeedfffa52345e9a`) — dùng cho huấn luyện và kiểm định chéo 5-fold theo `eTLD+1`.
- **`data/vn_eval.csv`** (`1.022` URL duy nhất; `700` tên miền đăng ký `eTLD+1`; `SHA-256: 5cae3e35456c40e8107af02e583c71900279aded1f5c12f553786f7fd8d2a512`) — tập kiểm thử độc lập ngữ cảnh Việt Nam (`0` tên miền `eTLD+1` trùng với `data/urls.csv`).

---

## 1. Tổng hợp các nguồn dữ liệu đã thu thập (`2026-12-08`)

| Nguồn | Tác giả / Đơn vị phát hành | Công trình / Liên kết tài liệu | Giấy phép | Tệp gốc & SHA-256 | Số dòng hợp lệ sử dụng |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Hannousse & Yahiouche (2021)** | Abdelhakim Hannousse, Salima Yahiouche | *Engineering Applications of Artificial Intelligence* 104 (2021) 104347 (`arXiv:2010.12847`); Hugging Face `pirocheto/phishing-url` | **CC BY 4.0** | `hannousse_train.parquet` (`79a776a41e7f5c8a51d24ec6802284887fbdee296c5e09e8d881fc6c4852cc43`) + `hannousse_test.parquet` (`8131f6e48b58136dac0222b419104d19d7d47938483d0a458403113750222a07`) | `11.426` dòng (`5.715` benign + `5.712` phishing gốc; loại `1` dòng trùng miền với `vn_eval` và `3` dòng URL không hợp lệ) |
| **2. PhishVN v3.1.1 (NCSC Verified Core)** | Thai Nguyen Vu (ĐH Giao thông Vận tải TP.HCM) | *Data in Brief* 68 (2026) 113195 (`DOI: 10.1016/j.dib.2026.113195`); Mendeley Data (`DOI: 10.17632/b97hxbxtpd.5`) | **CC BY 4.0** | `PhishVN_v3.1.1_open.zip` (`4c610431fd275d8348695653eeacdece861dc7dc65ab09a2068d519247988968`) | `4.152` dòng vào `urls.csv` (`2.076` `tinnhiemmang` + `2.076` `tinnhiem_web`/`tinnhiem_org`/`tranco_vn` từ split `train`); `1.022` dòng vào `vn_eval.csv` (`511` phishing + `511` benign từ split `val`/`test`) |
| **3. OpenPhish Community Feed** | OpenPhish | Nguồn cấp cộng đồng công khai (`openphish/public_feed`, ảnh chụp ngày `2026-12-08`) | Community Feed Attribution | `openphish_feed.txt` (`6220961d4be67411fdae1b8099b42c3f89297967ed60e90fb78c5917f0da03c1`) | `300` URL phishing mới |

> **Lưu ý chọn lọc nguồn:** Đã chủ động **không** ghép thêm tập *UCI PhiUSIIL* vào `urls.csv` dù mã nguồn hỗ trợ đọc định dạng đó, vì qua kiểm toán cho thấy 100% mẫu an toàn trong PhiUSIIL dùng `https://` và 100% có đường dẫn gốc (`path_length = 1`), dễ tạo thiên lệch đường tắt (*Shortcut Bias*). Tương tự, với *PhishVN v3.1.1*, chỉ sử dụng phân hệ xác minh cấp `gold`/`silver` (NCSC Tín Nhiệm Mạng & Tranco VN), không đưa phân hệ cộng đồng `bronze` (`chongluadao`, có ~12,1% nhiễu nhãn theo tài liệu gốc của PhishVN) vào tập chuẩn.

---

## 2. Chi tiết chuẩn hóa & Khử rò rỉ dữ liệu

1. **Chuẩn hóa giao thức trên PhishVN v3.1.1 (tránh thiên lệch giao thức):**
   - Trong `PhishVN v3.1.1`, `tinnhiem_org` đã kèm sẵn `http://`/`https://`, còn `tinnhiemmang`, `tinnhiem_web` và `tranco_vn` lưu dạng tên miền/chuỗi bỏ giao thức (`url_norm`) vì tác giả gốc loại bỏ `is_https` khỏi đặc trưng.
   - Để đáp ứng định dạng đầu vào `http://`/`https://` của bộ kiểm định `SafeLink VN` mà **không gây thiên lệch HTTPS giữa hai lớp**, các dòng chưa có tiền tố giao thức ở **cả hai lớp (`benign` và `phishing`)** được chuẩn hóa đồng nhất bằng tiền tố `https://` (`8.391` bản ghi benign toàn bộ core và `2.587` bản ghi phishing được gắn tiền tố đồng bộ trước khi lấy mẫu cân bằng).
2. **Loại trùng lặp, xung đột nhãn & tách `eTLD+1`:**
   - Khử `1` URL trùng giữa các nguồn trong `data/urls.csv`; số URL xung đột nhãn (vừa `0` vừa `1`): `0`.
   - Loại `1` URL trong Hannousse có cùng tên miền `eTLD+1` với `data/vn_eval.csv`.
   - Kiểm chứng chương trình: **Giao điểm tập tên miền `eTLD+1` giữa `data/urls.csv` và `data/vn_eval.csv` bằng `0`**.
3. **An toàn thu thập & quyền riêng tư:**
   - Tập dữ liệu chỉ lưu chuỗi URL dạng văn bản đã công khai; quá trình thu thập (`scripts/collect_datasets.py`) chỉ tải các tệp lưu trữ/nguồn cấp công khai vào `data/raw/` (không truy cập, không phân giải DNS và không gửi yêu cầu HTTP tới bất kỳ URL lừa đảo nào).

---

## 3. Kết quả kiểm toán Shortcut Bias (`prepare_dataset.py`)

| Tập dữ liệu | Lớp 0 (Benign) | Lớp 1 (Phishing) | Chênh lệch HTTPS | Chênh lệch Path > 1 | Cảnh báo |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`data/urls.csv`** (`15.877` mẫu) | `7.790` mẫu (`HTTPS: 59,29%`, `Path>1: 45,04%`) | `8.087` mẫu (`HTTPS: 51,32%`, `Path>1: 57,65%`) | `7,97%` (`< 30%`) | `12,61%` (`< 30%`) | `0` cảnh báo |
| **`data/vn_eval.csv`** (`1.022` mẫu) | `511` mẫu (`HTTPS: 99,80%`, `Path>1: 0,39%`) | `511` mẫu (`HTTPS: 100,00%`, `Path>1: 0,20%`) | `0,20%` (`< 30%`) | `0,19%` (`< 30%`) | `0` cảnh báo |

Bản ghi máy đầy đủ được lưu kèm tại `data/dataset_manifest.json` và `data/vn_eval_manifest.json`.
