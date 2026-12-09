# Hiểu về AI qua Bài toán SafeLink VN

## Phần 1 — Bài toán tổng quan & Đóng góp của SafeLink VN

### 1. Vấn đề thực tế cần giải quyết
Mỗi ngày, nhiều người dùng nhận được đường link hoặc mã QR giả danh ngân hàng, ví điện tử hay cổng dịch vụ công (`VNeID`) qua tin nhắn SMS và Zalo. Kẻ xấu liên tục đổi tên miền mới (`.xyz`, `.top`), dùng link rút gọn (`bit.ly`) hoặc đánh tráo vài ký tự gần giống hệt (như đổi số `1` thành chữ `i` trong `v1etcombank`, hay dùng chữ `о` tiếng Nga giống hệt chữ `o`). Cách làm cũ chỉ lưu danh sách link từng bị tố cáo nên gặp link mới là lọt ngay.

### 2. Bài toán đặt ra (`Đầu vào → Yêu cầu → Đầu ra`)
- **Đầu vào:** Một chuỗi đường link, một đoạn tin nhắn SMS hoặc ảnh chứa mã QR **ngay trước khi người dùng bấm mở**.
- **3 yêu cầu thực tế:**
  1. Chạy **100% trên máy của người dùng**, không gửi đường link ra mạng và không mở thử trang web đó.
  2. Chạy thật nhẹ và tức thì ngay khi vừa dán link hoặc rê chuột lên liên kết.
  3. **Giúp người dùng tự nâng cao cảnh giác:** Không chỉ phán "nguy hiểm" chung chung, mà chỉ ra rõ link đáng ngờ ở chỗ nào (tên miền lạ, đánh tráo ký tự hay từ khóa lừa đảo) để lần sau chính người dùng cũng tự nhận ra được bằng mắt thường.
- **Đầu ra:** 3 mức kết luận rõ ràng (**An toàn** · **Cần xem lại** · **Nguy cơ cao**) kèm hình giải phẫu đường link.

### 3. Bốn đóng góp chính của đề tài SafeLink VN
1. **Nhẹ và hoàn toàn ngoại tuyến:** Toàn bộ bộ trọng số sau khi học xong chỉ nặng **`81,0 KB`**, chấm 1 đường link mất dưới **`1 mili-giây`** với **`0` kết nối mạng**.
2. **Hiểu riêng ngữ cảnh Việt Nam:** Thiết kế thêm **8 dấu hiệu tiếng Việt** (bắt giả danh `.gov.vn`, ngân hàng Việt, ví điện tử và chữ cái Nga hoặc Hy Lạp đồng dạng) thay vì chỉ dùng dấu hiệu chung của nước ngoài.
3. **Minh bạch từng con số (không "hộp đen"):** Hiển thị rõ từng dấu hiệu nào kéo điểm về *An toàn* (điểm âm) và từng dấu hiệu nào kéo điểm về *Lừa đảo* (điểm dương), cộng lại khớp đúng kết quả máy báo.
4. **Biết "ngập ngừng" đúng lúc:** Khi gặp đường link mập mờ hoặc link rút gọn bị che đích, máy chủ động xếp vào vùng **Cần xem lại** để nhắc người dùng kiểm tra thêm, tránh đoán liều.

---

## Phần 2 — Theo dõi 1 đường link đi từ đầu đến cuối (Data Pipeline)

Khi bạn dán link `"http://v1etcombank-login.xyz/xacminh"` vào SafeLink VN, dữ liệu bên trong biến đổi qua **6 chặng liên tiếp** dưới đây:

![Đường đi dữ liệu từ đầu đến cuối với 1 ví dụ thật](reports/figures/data_pipeline_vi_du_that.png)

| Chặng | Dữ liệu đang có dạng gì? | Hệ thống làm gì ở chặng này? | Dữ liệu biến đổi thành gì? |
| :---: | :--- | :--- | :--- |
| **0** | Chuỗi chữ thô: `"http://v1etcombank-login.xyz/xacminh"` | Nhận chuỗi đầu vào, chưa truy cập mạng. | Chuỗi 36 ký tự nối liền nhau. |
| **1** | Chuỗi 36 ký tự | Cắt tách theo dấu `:`, `/`, `.` thành 4 mảnh cấu tạo. | **Giao thức:** `http` · **Phần phụ:** *(không có)* · **Tên miền chính:** `v1etcombank-login.xyz` · **Đuôi:** `/xacminh` |
| **2** | 4 mảnh chữ | Đo **24 con số** (dấu hiệu) + bỏ `http://` để cắt thành các **mảnh 3–5 chữ cái**. | • *Bảng 24 số:* `độ dài = 36`, `https = 0`, `nhét tên ngân hàng = 1`, `giả 1→i = 100%`, `từ "login" = 1`, `từ "xacminh" = 1`, `.gov/.edu = 0`…<br>• *28 mảnh chữ:* `"v1e"`, `"1et"`, `".xy"`, `"xyz"`, `"-lo"`, `"min"`… |
| **3** | Bảng 24 số + 28 mảnh chữ | Quy các số về cùng thước đo chuẩn rồi nhân với bảng trọng số `81,0 KB` đã học sẵn. | • *Nhét ngân hàng miền lạ:* **`+2,09`** · *Từ `"login"`:* **`+1,52`** · *Từ `"xacminh"`:* **`+1,32`** *(Tổng 24 dấu hiệu = **`+5,65`**)*<br>• *28 mảnh chữ (`"xyz" +0,34`, `".xyz" +0,31`…):* **`+1,15`** |
| **4** | Các điểm cộng (`+`) và trừ (`−`) | Cộng hết cùng điểm xuất phát gốc (`+1,38`) rồi ép về thang `0% → 100%`. | `+1,38 + 5,65 + 1,15 = +8,18` → **`99,97%`** |
| **5** | Xác suất **`99,97%`** | So sánh với 2 mốc thận trọng (`An toàn ≤ 36,95%`, `Nguy cơ cao ≥ 67,70%`). | **`NGUY CƠ CAO`** kèm danh sách lý do cụ thể bằng tiếng Việt. |

* **Đối chiếu ngay cùng đường đi trên link sạch `"https://dichvucong.gov.vn/p/home/dvc-trang-chu.html"`:**
  Ở Chặng 2, đặc trưng `.gov.vn` bật sáng thành `1` và không có từ khóa lừa đảo → sang Chặng 3 riêng đuôi `.gov.vn` kéo mạnh **`-4,56`** → Chặng 4 cộng thành `+1,38 - 5,44 - 1,81 = -5,87` → xác suất còn **`0,28%`** (`≤ 36,95%`) → Chặng 5 kết luận **`AN TOÀN`**.

---

## Phần 3 — Bên trong quá trình "Máy tự học" bộ trọng số `81,0 KB`

![Quy trình huấn luyện bên trong SafeLink VN](reports/figures/huong_dan_quy_trinh_ai.png)

Để máy tự tìm được những con số như `+2,09` hay `-4,56` ở Chặng 3 phía trên, quá trình dạy máy diễn ra theo 4 bước sau:

### Bước 1 — Chuẩn bị dữ liệu có sẵn đáp án (`0` hoặc `1`)
Nhóm thu thập sẵn **`15.877` đường link** đã kiểm chứng và gắn nhãn đáp án: **`0` = An toàn**, **`1` = Lừa đảo**. Ví dụ 4 đường link mẫu:

| STT | Đường link đưa vào học | Nhãn đáp án | Vì sao gắn nhãn này? |
| :---: | :--- | :---: | :--- |
| 1 | `https://dichvucong.gov.vn/p/home/dvc-trang-chu.html` | **`0` (An toàn)** | Cổng dịch vụ công chính thức của Chính phủ (`.gov.vn`). |
| 2 | `https://vnexpress.net/vietcombank-tang-lai-suat-4700000.html` | **`0` (An toàn)** | Bài báo chính thống nhắc tên ngân hàng trong nội dung bài. |
| 3 | `http://v1etcombank-login.xyz/xacminh` | **`1` (Lừa đảo)** | Đổi số `1` thành `i`, dùng đuôi `.xyz`, gắn từ `xacminh`. |
| 4 | `https://vietcоmbank.com.vn/login` | **`1` (Lừa đảo)** | Nhìn giống hệt Vietcombank thật nhưng chữ `о` là chữ **tiếng Nga**. |

### Bước 2 — Chuyển cả `15.877` link thành Bảng số (như Chặng 2 ở Phần 2)

| Đường link mẫu | Độ dài | Đuôi `.gov.vn` / `.edu.vn` | Nhét tên ngân hàng vào miền lạ | Mức giả thương hiệu VN | Từ khóa lừa đảo tiếng Việt | Dùng chữ ẩn nước ngoài | Ví dụ mảnh 3–5 chữ cái |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **1. `dichvucong.gov.vn/...`** | 51 | **1** | 0 | 0,0 | 0 | 0 | `dic`, `gov`, `.vn`, `chu` |
| **2. `vnexpress.net/vietcombank-...`** | 60 | 0 | **0** *(miền chính là vnexpress.net)* | 0,44 | 0 | 0 | `vne`, `pre`, `.ne`, `tin` |
| **3. `v1etcombank-login.xyz/xacminh`** | 36 | 0 | **1** | **1,0 (100%)** | **1** | 0 | `v1e`, `1et`, `.xy`, `xyz` |
| **4. `vietcоmbank.com.vn/login`** | 32 | 0 | **1** *(tên thật bị sai vì chữ Nga)* | **1,0 (100%)** | 0 | **1** *(chữ `о` Nga)* | `vie`, `iet`, `xn-`, `.vn` |

- **Bài báo `vnexpress.net` không bị báo nhầm:** Chữ `vietcombank` chỉ nằm ở tiêu đề bài viết, không nằm trong tên miền giả và không đi kèm từ khóa mật khẩu, nên cột *"nhét ngân hàng vào miền lạ"* bằng **`0`**.
- **Link chữ Nga bị bắt ngay:** Máy đổi chữ `о` tiếng Nga thành mã ẩn quốc tế `xn--vietcmbank-ivi.com.vn` và quy đổi về chữ `o` thường để đối chiếu → bật sáng đồng thời cả *"dùng chữ ẩn"* (`1`) lẫn *"giả thương hiệu 100%"* (`1,0`).

### Bước 3 — Máy tự chỉnh trọng số qua 4 nhịp lặp đi lặp lại
1. **Bắt đầu:** Máy gán tất cả trọng số bằng **`0`**.
2. **Đoán thử:** Cộng các đặc trưng nhân trọng số hiện tại để đoán xác suất `0% → 100%`.
3. **So đáp án thật & Sửa lỗi:**
   - Gặp link số 3 (`nhãn = 1`) mà máy mới đoán `40%` → máy **tăng trọng số dương (`+`)** cho các dấu hiệu có mặt (`nhét tên ngân hàng`, `xyz`, `v1e`).
   - Gặp link số 1 (`nhãn = 0`) có đuôi `.gov.vn` → máy **giảm trọng số về âm (`−`)** cho dấu hiệu `.gov.vn`.
4. **Đúc kết:** Lặp nhiều vòng trên toàn bộ `15.877` link đến khi đoán khớp nhất thì lưu thành **bảng trọng số chuẩn `81,0 KB`**.

---

## Phần 4 — Bốn nguyên lý giúp AI trung thực (không "học vẹt")

### 1. Vì sao dùng Học máy thay cho viết tay `if-else`?
- Viết luật cứng thủ công (`rule_based_baseline`) dễ bị kẻ xấu lách bằng cách đổi vài chữ cái nên chỉ đạt điểm **`F1 = 20,9%`** (`0,2094`).
  *Ý nghĩa của điểm `F1`:* Chạy từ `0%` đến `100%`, chỉ đạt điểm cao khi máy **vừa chặn trúng nhiều link lừa đảo, vừa ít báo nhầm link sạch** (`20,9%` nghĩa là bỏ sót hoặc báo nhầm rất nặng).
- Khi cho AI tự học, điểm `F1` cải thiện rõ theo từng mô hình:
  - **Cây hỏi – đáp (`Decision Tree`):** **`79,2%`** (dễ hiểu nhưng dễ học thuộc bài cũ nếu hỏi quá nhiều tầng).
  - **Nhiều cây bỏ phiếu (`Random Forest`):** **`83,9%`** (150 cây hỏi khác nhau cùng bỏ phiếu giảm bớt học vẹt).
  - **Mô hình Lai SafeLink VN (`24 dấu hiệu VN + Mảnh chữ`):** **`91,0%`** trên kiểm định chéo và **`93,3%`** trên tập Việt Nam độc lập — vừa nhẹ `81,0 KB`, vừa giải thích rành mạch từng con số.

### 2. Tránh bẫy "Học tủ" dữ liệu và bẫy "Lọt đề thi"
- **Bẫy "Học tủ":** Bộ dữ liệu quốc tế `PhiUSIIL` có 100% link sạch dùng `https://` và đều là trang chủ ngắn. Nếu đưa vào, AI sẽ đoán bừa hễ có `https://` là an toàn dù hơn nửa số trang lừa đảo hiện nay cũng dùng `https://`. SafeLink VN loại bỏ bộ này và giữ độ chênh lệch `https://` giữa hai lớp chỉ ở mức **`8,0%`**.
- **Bẫy "Lọt đề thi":** Nếu 1 trang web xấu có 50 đường link đuôi khác nhau mà chia ngẫu nhiên 80/20, cùng một trang web sẽ lọt sang cả phần học lẫn đề thi (`638` trang web và **`48,2%`** đề thi bị lộ). SafeLink VN gom toàn bộ đường link của cùng một tên miền chính (`eTLD+1`, gồm cả `.com.vn`, `.gov.vn`, `.edu.vn`) vào cùng một bên để **tỷ lệ lộ đề bằng `0%`**.

### 3. Hai ngưỡng thận trọng & Cách xử lý link rút gọn
- Thay vì cắt đôi cứng ở mốc `50%`, hệ thống tính 2 mốc bảo chứng ở độ tin cậy `95%`: dưới **`36,95%`** là **An toàn**, từ **`67,70%`** trở lên là **Nguy cơ cao**, khoảng giữa (**`36,95% – 67,70%`**) chuyển sang **Cần xem lại**. Nhờ giữ lại `10,7%` ca mập mờ để người dùng tự kiểm tra, độ chính xác `F1` trên `89,3%` ca kết luận tăng từ `91,0%` lên **`94,4%`**.
- Với **link rút gọn** (như `https://bit.ly/3xAbCdE`), đích thật bị che nên chuỗi ngoài của link sạch và link xấu giống hệt nhau; hệ thống chủ động báo **Cần kiểm tra thêm** và gợi ý xem trước đích (như thêm dấu `+` sau `bit.ly/...+`).

### 4. Kết quả đo sức thật trên tập Việt Nam độc lập (`1.022` URL mới)
- **Độ tin khi báo xấu (`Precision` = `97,0%`):** Cứ 100 lần báo nguy hiểm thì đúng thật tới 97 lần (chỉ báo nhầm `14` trên `511` link sạch).
- **Tỷ lệ vớt link xấu (`Recall` = `89,8%`):** Trong `511` link lừa đảo thật, chặn trúng `459` link.
- **Thử thách link tương lai (`≤ 2022` học → `≥ 2023` thi trên `1.645` tên miền mới):** Cây hỏi–đáp tụt còn **`49,8%`**, Rừng ngẫu nhiên còn **`64,8%`**, riêng Mô hình Lai giữ vững **`83,4%`**.
- **Chặn `6/6` chiêu ngụy trang đối kháng:** Riêng ca giả cổng công bằng chữ `'і'` tiếng Nga (`https://dіchvucong.gov.vn/hoso`), cả 3 mô hình cơ sở đều để lọt, duy nhất Mô hình Lai của SafeLink VN chặn được. Bỏ phạt từ `"login"` trên cổng ngân hàng HTTPS thật (`portal.vietcombank.com.vn/login`) giúp giảm điểm báo nhầm từ `93,8%` xuống `73,1%` mà không dùng danh sách trắng cứng.
- **Giới hạn cần nhớ:** Vì chạy 100% ngoại tuyến chỉ dựa trên chuỗi URL, AI không đọc được nội dung bên trong trang web; kết luận "An toàn" chỉ hỗ trợ cảnh báo sớm chứ không thay thế việc kiểm tra kênh chính thức.

---

## Phần 5 — Tự tay trải nghiệm lại từng bước trên `http://127.0.0.1:5000/pipeline-lab`

| Bạn muốn tận mắt xem phần nào? | Bấm ngay trên trang Dashboard |
| :--- | :--- |
| Dữ liệu sạch & bẫy `https://` | **Bước 1:** Xem 3 thẻ đầu trang và biểu đồ so sánh. |
| Tác hại chia đề ngẫu nhiên 80/20 | **Bước 2:** Bấm **"Thử xáo trộn lần khác"** nhìn dòng chảy cắt đôi tụt về `0%`. |
| Đường link biến thành 24 số & mảnh chữ | **Bước 3:** Chọn **Giả chữ 'о' tiếng Nga** rồi sửa trực tiếp vào ô link. |
| Máy tự học từ Bảng số + Nhãn | **Bước 4:** Bấm lần lượt cả **3 nút thí nghiệm** và xem bảng đối chiếu. |
| Hai ngưỡng thận trọng dịch chuyển | **Bước 5:** Kéo thanh sai sót (`2% ↔ 10%`) và kéo thanh điểm thử (`0% → 100%`). |
| Kết quả trên link tương lai & 6 chiêu ngụy trang | **Bước 6:** Xem biểu đồ cột ngang và 6 thẻ đối kháng. |
