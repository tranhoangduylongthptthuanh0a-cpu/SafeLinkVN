# Hướng dẫn Học sinh (Windows): Tải Code, Chạy 2 Giao diện, Học Dashboard & Đồng bộ GitHub

Tài liệu cầm tay cho học sinh dùng máy **Windows 10 / 11** để kéo mã nguồn **SafeLink VN** từ GitHub, chạy hai giao diện trên máy, tự học cách AI hoạt động và đẩy code đồng bộ khi chỉnh sửa.

---

## Phần 1 — Cài đặt & Kéo code về máy (chỉ làm bước cài ở lần đầu)

### 1.1. Cài 2 phần mềm nền
1. **Python 3.12:** Tải tại `https://www.python.org/downloads/`. Khi mở file cài, **BẮT BUỘC tick ô `Add python.exe to PATH`** ở dòng dưới cùng rồi mới bấm **Install Now**.
2. **Git cho Windows:** Tải tại `https://git-scm.com/downloads/win`, bấm **Next** liên tục để cài mặc định.

### 1.2. Tải code từ GitHub về máy (lần đầu)
Mở **Windows PowerShell** (hoặc chuột phải ngoài màn hình Desktop/ổ `D:\` → **Open in Terminal**) và chạy:

```powershell
git clone https://github.com/tranhoangduylongthptthuanh0a-cpu/SafeLinkVN.git
cd SafeLinkVN
```

> **Từ lần sau trở đi (khi thầy/bạn vừa cập nhật code mới):** Không cần `clone` lại nữa. Chỉ cần mở Terminal bên trong thư mục `SafeLinkVN` rồi gõ:
> ```powershell
> git pull origin main
> ```

### 1.3. Tạo môi trường riêng và cài thư viện (làm 1 lần đầu)
Đứng bên trong thư mục `SafeLinkVN`, chạy lần lượt 2 lệnh:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

*(Chờ khoảng 1–2 phút đến khi cài xong `Flask`, `scikit-learn`, `numpy`, `scipy`, `joblib`, `tldextract`, `matplotlib`, `pytest`).*

---

## Phần 2 — Chạy phần mềm & Ý nghĩa của từng giao diện

### 2.1. Lệnh bật hệ thống (mỗi khi sử dụng)
Mở PowerShell trong thư mục `SafeLinkVN` và chạy đúng 1 dòng:

```powershell
.\.venv\Scripts\python.exe app.py
```

Khi thấy dòng `* Running on http://127.0.0.1:5000`, **giữ nguyên cửa sổ PowerShell đó không tắt**, mở trình duyệt Chrome hoặc Microsoft Edge và truy cập **2 giao diện** sau:

| Giao diện / Công cụ | Đường dẫn / Cách mở | Vai trò & Ý nghĩa thực tế | Dùng khi nào? |
| :--- | :--- | :--- | :--- |
| **1. Giao diện Sử dụng chính (Người dùng cuối)** | `http://127.0.0.1:5000` | Kiểm tra link lừa đảo **100% ngoại tuyến** gồm 5 chế độ: *Phân tích 1 URL · Quét tin nhắn SMS/Zalo · Quét ảnh mã QR (Quishing) · Kiểm tra nhiều link · Minh bạch mô hình*. Giải phẫu tên miền + chỉ rõ từng đặc trưng/chữ cái kéo điểm về An toàn hay Nguy hiểm (`Zero-Blackbox`). | Khi người dùng/giám khảo muốn **thử chấm điểm thật** các đường link, tin nhắn Zalo, ảnh mã QR, hoặc xem bằng chứng minh bạch toán học. |
| **2. Giao diện Học quy trình AI (Dashboard Live)** | `http://127.0.0.1:5000/pipeline-lab` | Phòng thực hành **6 bước trực quan** cho học sinh THPT: quan sát từ lúc làm sạch dữ liệu → chia đề công bằng → tách dấu hiệu khi đang gõ → bấm tự dạy AI trực tiếp → kéo thanh trượt ngưỡng thận trọng → xem thử thách link tương lai. | Khi học sinh **tự học hiểu bản chất AI**, thực hành thí nghiệm so sánh (`Ablation`, rò rỉ đề) và luyện thuyết trình thi KHKT. |
| **3. Tiện ích trình duyệt (Tùy chọn)** | Mở `chrome://extensions` hoặc `edge://extensions` → bật **Developer mode** → **Load unpacked** → chọn thư mục `SafeLinkVN\extension` | Chạy ngầm ngay trong trình duyệt (`permissions: []` — không gửi dữ liệu ra mạng), tự gắn huy hiệu cảnh báo khi rê chuột qua đường link trên web hoặc kiểm tra nhanh trong cửa sổ nhỏ. | Khi muốn demo **ứng dụng bảo vệ thực tế** ngay khi lướt web mà không cần bật Terminal/Flask. |

*(Khi dùng xong muốn tắt máy chủ Flask, bấm vào cửa sổ PowerShell đang chạy và nhấn **`Ctrl + C`**).*

---

## Phần 3 — Hướng dẫn học từng bước trên Dashboard (`/pipeline-lab`)

Mở `http://127.0.0.1:5000/pipeline-lab` và đi lần lượt từ **Bước 1 → Bước 6** theo hướng dẫn thực hành sau:

1. **Bước 1 — Chuẩn bị dữ liệu:**
   - **Thao tác:** Xem 3 thẻ số liệu đầu trang (`15.877` link học từ `9.464` trang web, `1.022` link Việt Nam thi riêng không trùng trang web nào), nhìn biểu đồ thanh ngang so sánh tỷ lệ `https://` giữa SafeLink VN và bộ dữ liệu hay bị *"học tủ"*, lọc xem thử vài link mẫu (đã khóa ký tự `[.]` nên không bấm nhầm được).
   - **Điểm cần nhớ:** Dữ liệu phải cân bằng tỷ lệ HTTPS giữa link sạch và link lừa đảo để AI không "học vẹt" cứ thấy `https://` là tin ngay.
2. **Bước 2 — Chia đề thi công bằng:**
   - **Thao tác:** Quan sát sơ đồ đường nét đứt màu đỏ so với đường liền màu xanh, rồi bấm **"Thử xáo trộn lần khác"** để đổi mã xáo trộn.
   - **Điểm cần nhớ:** Chia ngẫu nhiên 80/20 làm ~600 trang web bị cắt đôi sang cả phần học lẫn đề thi (`~47–48%` đề bị lộ!). Gom trọn mỗi trang web chính về 1 bên giúp kết quả thi phản ánh đúng sức thật trên tên miền lạ (`0%` lộ đề).
3. **Bước 3 — Máy "đọc" link ra sao:**
   - **Thao tác:** Bấm lần lượt 4 nút mẫu (nhất là mẫu **Giả chữ 'о' tiếng Nga** và **Link rút gọn**), sau đó **gõ trực tiếp vài chữ vào ô URL** (ví dụ gõ `https://portal.vietcombank.com.vn/login`) và nhìn phần *"Những dấu hiệu đang bật sáng"* tự nhảy ngay lập tức.
   - **Điểm cần nhớ:** Máy cắt bỏ `http://`/`https://` trước khi tách mảnh chữ cái 3–5 ký tự để tránh lệ thuộc khóa bảo mật, đồng thời đổi các chữ cái nước ngoài viết giống hệt sang chữ thường để phát hiện chiêu mạo danh.
4. **Bước 4 — Tự tay dạy AI (Trực tiếp):**
   - **Thao tác:** Bấm chạy lần lượt cả **3 nút thí nghiệm gợi ý**:
     1. *Cách chuẩn (Đủ 24 dấu hiệu + mảnh chữ)*
     2. *Thử bỏ 8 dấu hiệu tiếng Việt*
     3. *Thử chia đề bị lọt + học vẹt*
   - **Điểm cần nhớ:** So sánh 3 dòng vừa hiện trong **Bảng so sánh các lần bạn vừa thử** ở cuối trang: thí nghiệm (3) có điểm lúc học/thi thử ảo rất cao nhưng tụt khi gặp link VN mới; thí nghiệm (1) cân bằng cao nhất trên tập Việt Nam độc lập nhờ đủ 24 dấu hiệu + mảnh chữ. Dùng thêm ô **"Thử chấm 1 đường link trên AI bạn vừa dạy"** để so sánh trực tiếp 2 mô hình.
5. **Bước 5 — Khi nào AI nên ngập ngừng:**
   - **Thao tác:** Kéo thử **Thanh 1** (`Mức sai sót cho phép`) giữa `2%`, `5%` và `10%`; kéo **Thanh 2** (`Điểm nghi ngờ của 1 đường link`) chạy qua 3 vùng trên biểu đồ.
   - **Điểm cần nhớ:** Muốn AI chắc chắn hơn (`α = 2%`), 2 ranh giới tự động giãn rộng ra → giữ lại vùng vàng *"Nhờ người xem lại"* cho các ca mập mờ như link giả chữ Nga (`54,8%`) thay vì ép máy đoán liều.
6. **Bước 6 — Thử thách ngoài đời thật:**
   - **Thao tác:** Quan sát biểu đồ cột ngang khi cho AI học link cũ (`≤ 2022`) rồi thi trên link tương lai (`≥ 2023`, trong đó mô hình kết hợp giữ được `83,4%` so với `49,8%` của cây hỏi-đáp đơn thuần) và kiểm tra 6 thẻ chiêu ngụy trang đều báo **`ĐÃ CHẶN`**.

---

## Phần 4 — Quy trình khi sửa code & đẩy đồng bộ lên GitHub

Mỗi khi các em chỉnh sửa code, giao diện hoặc dữ liệu trên máy Windows, **làm đúng 5 bước tuần tự** sau để tránh xung đột với GitHub:

1. **Bước A — Kéo bản mới nhất về trước khi sửa:**
   ```powershell
   git pull origin main
   ```
2. **Bước B — Chỉnh sửa code / giao diện.**
   *(Nếu chỉ sửa HTML/CSS/chú thích thì bỏ qua bước C. Nếu sửa công thức đặc trưng trong `feature_extraction.py`, sửa mô hình trong `models.py`/`train_model.py`, hoặc thêm dữ liệu vào `data\`, BẮT BUỘC chạy lại huấn luyện & xuất trọng số web):*
   ```powershell
   .\.venv\Scripts\python.exe train_model.py --data data\urls.csv --vn-eval data\vn_eval.csv --model-out model.joblib --report-dir reports
   .\.venv\Scripts\python.exe scripts\export_web_model.py
   ```
3. **Bước C — Chạy kiểm thử tự động trước khi đẩy (Bắt buộc đạt 7/7):**
   ```powershell
   .\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -v tests\test_safelink.py
   ```
4. **Bước D — Kiểm tra những file sắp đẩy lên GitHub:**
   ```powershell
   git status
   ```
   *(Đảm bảo chỉ hiện các file mã nguồn/tài liệu đã sửa, không có thư mục rác hay file tạm).*
5. **Bước E — Đóng gói commit và đẩy lên GitHub:**
   ```powershell
   git add .
   git commit -m "Mô tả ngắn gọn phần vừa sửa (tiếng Việt không dấu hoặc tiếng Anh)"
   git push origin main
   ```

> **Lưu ý khi `git push` lần đầu trên Windows:**
> - Nếu Git chưa nhớ tên bạn, chạy 2 lệnh định danh (chỉ 1 lần):
>   ```powershell
>   git config --global user.name "Ten Cua Em"
>   git config --global user.email "email_dang_ky_github@gmail.com"
>   ```
> - Khi gõ `git push origin main` lần đầu, Windows sẽ bật cửa sổ **GitHub Sign in** → bấm **Sign in with your browser** và xác nhận đăng nhập là xong.

---

## Phần 5 — Xử lý nhanh 4 lỗi hay gặp trên Windows

| Lỗi gặp phải | Nguyên nhân | Cách khắc phục ngay |
| :--- | :--- | :--- |
| `'python' is not recognized...` | Quên tick `Add python.exe to PATH` khi cài Python. | Cài lại Python nhớ tick ô đó, hoặc thử dùng `py -m venv .venv` rồi gọi `.\.venv\Scripts\python.exe` như hướng dẫn trên. |
| Lỗi đỏ `running scripts is disabled on this system` | PowerShell chặn chạy file `Activate.ps1`. | **Không cần chạy lệnh `activate`.** Cứ gõ thẳng `.\.venv\Scripts\python.exe ...` là chạy luôn không bao giờ vướng lỗi này. |
| Mở `app.py` báo cổng `5000` đang bị chiếm | Đã có một cửa sổ `app.py` khác đang chạy ngầm. | Tắt cửa sổ cũ (`Ctrl + C`), hoặc đổi cổng nhanh bằng cách chạy `.\.venv\Scripts\python.exe -c "from app import app; app.run(port=5050)"` rồi vào `http://127.0.0.1:5050`. |
| `git push` báo `! [rejected] non-fast-forward` | Trên GitHub đã có commit mới hơn máy em. | Chạy `git pull --rebase origin main` trước rồi mới chạy lại `git push origin main`. |
