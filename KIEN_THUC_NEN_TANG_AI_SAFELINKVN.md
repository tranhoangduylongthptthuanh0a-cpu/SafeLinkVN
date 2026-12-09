# Hướng dẫn Dễ hiểu về AI qua Bài toán SafeLink VN
*(Viết ngắn gọn, không dùng từ chuyên ngành khó hiểu — dành riêng cho học sinh THPT nắm bản chất cách một hệ thống AI học và hoạt động từ đầu đến cuối)*

---

## Phần 1 — Bài toán tổng quan & Đóng góp của SafeLink VN

### 1. Vấn đề thực tế cần giải quyết
Mỗi ngày, rất nhiều học sinh và phụ huynh nhận được đường link hoặc mã QR giả danh ngân hàng, ví điện tử hay cổng dịch vụ công (`VNeID`) qua tin nhắn SMS và Zalo. Kẻ xấu liên tục đổi tên miền mới (`.xyz`, `.top`), dùng link rút gọn (`bit.ly`) hoặc đánh tráo vài ký tự giống hệt (như đổi số `1` thành chữ `i` trong `v1etcombank`, hay dùng chữ `о` tiếng Nga giống hệt chữ `o`). Cách làm cũ chỉ lưu danh sách các link từng bị tố cáo nên gặp link mới là lọt ngay.

### 2. Bài toán đặt ra (`Đầu vào → Yêu cầu → Đầu ra`)
- **Đầu vào:** Một đường link, một đoạn tin nhắn SMS hoặc ảnh chứa mã QR **ngay trước khi người dùng bấm mở**.
- **3 yêu cầu thực tế:**
  1. Chạy **100% trên máy của người dùng**, không gửi đường link ra mạng và không mở thử trang web đó.
  2. Chạy thật nhẹ và nhanh ngay khi vừa dán link hoặc rê chuột lên liên kết.
  3. **Giúp người dùng tự nâng cao cảnh giác:** Không chỉ phán "nguy hiểm" chung chung, mà chỉ ra rõ link đáng ngờ ở chỗ nào (tên miền lạ, đánh tráo ký tự hay từ khóa lừa đảo) để lần sau chính học sinh cũng tự nhận ra được bằng mắt thường.
- **Đầu ra:** 3 mức kết luận rõ ràng (**An toàn** · **Cần xem lại** · **Nguy cơ cao**) kèm bảng giải phẫu đường link.

### 3. Bốn đóng góp chính của đề tài SafeLink VN
1. **Nhẹ và hoàn toàn ngoại tuyến:** Toàn bộ "bộ não" mô hình sau khi học xong chỉ nặng **`81,0 KB`**, chấm 1 đường link mất dưới **`1 mili-giây`** với **`0` kết nối mạng**.
2. **Hiểu riêng ngữ cảnh Việt Nam:** Thiết kế thêm **8 dấu hiệu tiếng Việt** (bắt giả danh `.gov.vn`, ngân hàng Việt, ví điện tử và chữ cái Nga/Hy Lạp đồng dạng) thay vì chỉ dùng dấu hiệu chung của nước ngoài.
3. **Minh bạch từng con số (không "hộp đen"):** Hiển thị từng dấu hiệu nào kéo điểm về *An toàn* (điểm âm) và từng dấu hiệu nào kéo điểm về *Lừa đảo* (điểm dương), cộng lại khớp đúng kết quả máy báo.
4. **Biết "ngập ngừng" đúng lúc:** Khi gặp đường link mập mờ hoặc link rút gọn bị che đích, máy chủ động xếp vào vùng **Cần xem lại** để nhắc người dùng kiểm tra thêm, tránh đoán liều.

---

## Phần 2 — Một vòng làm thật từ A đến Z với 4 đường link mẫu

![Quy trình hoạt động bên trong SafeLink VN](reports/figures/huong_dan_quy_trinh_ai.png)

```mermaid
flowchart LR
  A["1. Dữ liệu có sẵn đáp án (0 / 1)"] --> B["2. Đổi mỗi link thành Bảng số (Đặc trưng)"]
  B --> C["3. Máy thử đoán → So đáp án → Chỉnh điểm (+ / −)"]
  C --> D["Bộ trọng số 81,0 KB đã học xong"]
  D --> E["4. Chấm link mới → An toàn / Xem lại / Nguy hiểm"]
```

Hãy theo dõi từng bước xem máy tính làm gì với **4 đường link thật** dưới đây:

### Bước 1 — Chuẩn bị dữ liệu có sẵn và gắn nhãn đáp án (`0` hay `1`)
Để dạy được AI, trước hết nhóm thu thập sẵn **`15.877` đường link** đã được kiểm chứng và gắn sẵn đáp án (gọi là **nhãn**): **`0` = Link an toàn**, **`1` = Link lừa đảo**. Ví dụ 4 mẫu tiêu biểu:

| STT | Đường link đưa vào học | Nhãn đáp án thật | Lý do gắn nhãn |
| :---: | :--- | :---: | :--- |
| 1 | `https://dichvucong.gov.vn/p/home/dvc-trang-chu.html` | **`0` (An toàn)** | Cổng dịch vụ công chính thức của Chính phủ (`.gov.vn`). |
| 2 | `https://vnexpress.net/vietcombank-tang-lai-suat-4700000.html` | **`0` (An toàn)** | Bài báo chính thống nhắc tên ngân hàng trong nội dung bài, không phải giả mạo. |
| 3 | `http://v1etcombank-login.xyz/xacminh` | **`1` (Lừa đảo)** | Đổi số `1` thành `i`, dùng đuôi `.xyz`, nhét chữ `xacminh` ở đuôi. |
| 4 | `https://vietcоmbank.com.vn/login` | **`1` (Lừa đảo)** | Nhìn giống hệt Vietcombank thật nhưng chữ `о` là chữ **tiếng Nga**, không phải chữ `o` Latin. |

### Bước 2 — Tách mảnh và chuyển mỗi đường link thành "Bảng số" (*Đặc trưng*)
Máy tính không hiểu nghĩa của chữ như con người mà chỉ cộng – trừ được các con số. Vì vậy, chương trình đọc từng đường link, tách thành 4 phần (*Giao thức · Phần phụ · Tên miền chính · Đường dẫn*) rồi đo ra **24 con số** (gọi là **24 đặc trưng** — gồm 16 đặc trưng chung và 8 đặc trưng riêng cho tiếng Việt) cộng thêm **các mảnh ghép 3–5 chữ cái**:

| Đường link mẫu | Độ dài link | Đuôi `.gov.vn` hay `.edu.vn` | Chứa tên ngân hàng trên miền lạ | Mức giả tên thương hiệu VN | Từ khóa lừa đảo tiếng Việt | Dùng chữ ẩn nước ngoài | Ví dụ mảnh 3–5 chữ cái (bỏ `http/https`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **1. `dichvucong.gov.vn/...`** | 51 | **1** | 0 | 0,0 | 0 | 0 | `dic`, `gov`, `.vn`, `chu` |
| **2. `vnexpress.net/vietcombank-...`** | 60 | 0 | **0** *(tên miền chính là vnexpress.net)* | 0,44 | 0 | 0 | `vne`, `pre`, `.ne`, `tin` |
| **3. `v1etcombank-login.xyz/xacminh`** | 36 | 0 | **1** | **1,0 (100%)** | **1** (`xacminh`) | 0 | `v1e`, `1et`, `.xy`, `xyz` |
| **4. `vietcоmbank.com.vn/login`** | 32 | 0 | **1** *(tên thật bị sai vì dính chữ Nga)* | **1,0 (100%)** | 0 | **1** *(chữ `о` Nga)* | `vie`, `iet`, `xn-`, `.vn` |

> **Nhìn kỹ điểm hay ở Link số 2 và số 4:**
> - Với bài báo `vnexpress.net/vietcombank-...`, chữ `vietcombank` chỉ nằm ở phần tiêu đề bài báo chứ không nằm ở tên miền giả mạo hay kèm từ khóa đánh cắp mật khẩu, nên đặc trưng *"nhét tên ngân hàng trên miền lạ"* vẫn bằng **`0`** → máy không báo nhầm báo chí.
> - Với `vietcоmbank.com.vn/login`, máy đổi chữ `о` tiếng Nga sang dạng mã ẩn quốc tế `xn--vietcmbank-ivi.com.vn` và quy đổi về chữ `o` thường để so khớp → bật sáng cả hai cảnh báo *"mã ẩn"* và *"giả thương hiệu 100%"*.

### Bước 3 — Bên trong quá trình "Máy học": Mô hình làm gì với Bảng số và Nhãn?
Sau khi có Bảng số (đầu vào) và Nhãn `0`/`1` (đáp án đúng), thuật toán học máy **Mô hình Lai** (*Hybrid Logistic Regression*) học theo **4 nhịp lặp đi lặp lại** như học sinh luyện giải đề rồi tự chấm bài:

1. **Khởi tạo:** Ban đầu máy chưa biết dấu hiệu nào quan trọng nên gán mọi trọng số bằng **`0`**.
2. **Đoán thử:** Máy nhân giá trị từng đặc trưng với trọng số hiện tại, cộng hết lại thành một điểm tổng, rồi quy đổi ra xác suất từ `0%` đến `100%`.
3. **So đáp án thật & Tự sửa trọng số:**
   - Ví dụ gặp link số 3 (`nhãn = 1`) mà máy mới đoán `40%`, máy thấy mình đoán hơi thấp → tự động **cộng tăng trọng số dương (`+`)** cho những dấu hiệu đang xuất hiện ở link này (như *"giả tên thương hiệu"*, cụm `xyz`, `v1e`).
   - Gặp link số 1 (`nhãn = 0`) có đuôi `.gov.vn`, máy tự động **giảm trọng số về hướng âm (`−`)** cho đặc trưng *"đuôi `.gov.vn` / `.edu.vn`"*.
4. **Lặp hàng trăm lượt trên cả `15.877` link:** Sau khi xem đi xem lại toàn bộ dữ liệu và sửa sai dần, các trọng số ổn định lại thành một **bảng điểm chuẩn nặng `81,0 KB`**.

### Bước 4 — Đưa link mới vào mô hình đã học để ra kết quả
Khi người dùng nhập một đường link hoàn toàn mới, máy không cần học lại nữa mà chỉ lấy **bảng điểm `81,0 KB`** ra cộng đúng 1 lần theo công thức **"Chiếc cân hai đĩa"**:
- Dấu hiệu an toàn đặt quả cân sang bên **âm (`−`)**, dấu hiệu đáng ngờ đặt quả cân sang bên **dương (`+`)**.
- **Kết quả thật trên 2 ví dụ:**
  - Với **`https://dichvucong.gov.vn/p/home/dvc-trang-chu.html`**:
    Điểm gốc `+1,38` + 24 dấu hiệu **`-5,44`** *(riêng đuôi `.gov.vn` kéo tới `-4,56`)* + Mảnh chữ **`-1,81`** = **`-5,87`** → đổi sang xác suất là **`0,28%`** → **An toàn**.
  - Với **`http://v1etcombank-login.xyz/xacminh`**:
    Điểm gốc `+1,38` + 24 dấu hiệu **`+5,65`** *(nhét tên ngân hàng `+2,09`, từ khóa nhạy cảm `+1,52`, tiếng Việt `+1,32`)* + Mảnh chữ **`+1,15`** = **`+8,18`** → đổi sang xác suất là **`99,97%`** → **Nguy cơ cao**.

---

## Phần 3 — Bốn nguyên lý quan trọng giúp hệ thống trung thực (không "học vẹt")

### 1. Vì sao phải chọn thuật toán Học máy thay cho viết tay `if-else`?
- Nếu tự viết luật tay kiểu *"thấy chữ `login` hoặc không có `https` là chặn"*, kẻ lừa đảo đổi chữ khác là qua mặt ngay. Khi chạy thử bộ luật viết tay (`rule_based_baseline`) trên cùng dữ liệu, điểm **`F1` chỉ đạt `20,9%`** (`0,2094`).
  > *Giải thích cho học sinh:* **Điểm `F1`** chạy từ `0%` đến `100%`, phản ánh độ giỏi cân bằng của AI: **điểm `F1` chỉ cao khi máy vừa chặn trúng thật nhiều link lừa đảo, vừa ít báo nhầm link sạch** (`20,9%` nghĩa là báo nhầm hoặc bỏ sót rất nặng).
- Khi cho AI tự học từ dữ liệu, điểm `F1` tăng rõ rệt theo từng mô hình:
  - **Cây hỏi – đáp (`Decision Tree`):** **`79,2%`** *(giống trò chơi hỏi từng câu: có dấu chấm nhiều không? có từ OTP không? — dễ hiểu nhưng dễ học thuộc lòng nếu hỏi quá sâu)*.
  - **Nhiều cây cùng bỏ phiếu (`Random Forest`):** **`83,9%`** *(lấy 150 cây hỏi khác nhau rồi bỏ phiếu theo số đông để giảm học vẹt)*.
  - **Mô hình Lai của SafeLink VN (`24 dấu hiệu VN + Mảnh chữ`):** **`91,0%`** trên kiểm định chéo và **`93,3%`** trên tập Việt Nam độc lập — vượt cả các mô hình phức tạp hơn vì xử lý cực tốt các cụm ký tự ngắn trong URL.

### 2. Tránh bẫy "Học tủ" dữ liệu và bẫy "Lọt đề thi"
- **Bẫy "Học tủ" (*Shortcut Bias*):** Bộ dữ liệu quốc tế `PhiUSIIL` có **100% link sạch dùng `https://` và đều là trang chủ ngắn**. Nếu đưa vào, AI sẽ lười học bản chất mà cứ thấy `https://` là đoán an toàn — cực nguy hiểm vì hơn nửa link lừa đảo hiện nay cũng dùng `https://`. SafeLink VN đã loại bộ này và giữ độ chênh lệch `https://` giữa hai lớp chỉ ở mức **`8,0%`**.
- **Bẫy "Lọt đề thi" (*Data Leakage*):** Nếu 1 trang web xấu có 50 link đuôi khác nhau mà chia ngẫu nhiên 80/20, AI vừa học link đuôi `/1` ở phần học lại gặp đúng tên miền đó với đuôi `/2` ở phần thi thử (`638` trang web và **`48,2%`** đề thi bị lộ ở bước thử nghiệm). SafeLink VN gom toàn bộ các link chung một trang web chính (`eTLD+1`, gồm cả `.com.vn`, `.gov.vn`, `.edu.vn`) về cùng một phía để giữ **tỷ lệ lộ đề bằng `0%`**.

### 3. Hai ngưỡng thận trọng (*Split Conformal*) & Cách xử lý link rút gọn
- Thay vì ép máy cắt đôi cứng ở mốc `50%` (rất dễ đoán bừa với những link ở mức `48%–52%`), hệ thống tính sẵn hai mốc ở mức tin cậy `95%`:
  - Dưới **`36,95%`**: kết luận **An toàn**.
  - Từ **`67,70%`** trở lên: kết luận **Nguy cơ cao**.
  - Khoảng giữa (**`36,95% – 67,70%`**): xếp vào vùng **Cần xem lại (`Abstain`)** để nhắc người dùng kiểm tra kỹ trước khi bấm. Nhờ không đoán liều `10,7%` ca mập mờ này, độ chính xác `F1` trên `89,3%` ca còn lại tăng từ `91,0%` lên **`94,4%`**.
- Riêng **link rút gọn** (như `https://bit.ly/3xAbCdE`), tên miền đích bị che giấu nên chuỗi ngoài của link sạch và link độc giống hệt nhau. Máy chủ động báo **Cần kiểm tra thêm** và gợi ý người dùng xem trước đích thật (như thêm dấu `+` sau `bit.ly/...+`) thay vì báo nhầm oan uổng.

### 4. Đo sức thật ngoài đời như thế nào?
Trên **tập Việt Nam độc lập (`1.022` URL mới hoàn toàn)**:
- **Độ tin khi báo xấu (*Precision* = `97,0%`):** Cứ 100 lần AI hú còi báo nguy hiểm thì đúng thật tới 97 lần (chỉ báo nhầm `14` trên `511` link sạch).
- **Tỷ lệ vớt hết link xấu (*Recall* = `89,8%`):** Trong `511` link lừa đảo thật, máy bắt trúng `459` link.
- **Thử thách thời gian (*≤ 2022 học → ≥ 2023 thi trên 1.645 tên miền mới*):** Cây hỏi–đáp tụt xuống còn **`49,8%`**, Rừng ngẫu nhiên còn **`64,8%`**, trong khi Mô hình Lai vẫn giữ được **`83,4%`**.
- **6 chiêu ngụy trang tinh vi (`6/6`):** Riêng chiêu giả cổng công bằng chữ `'і'` tiếng Nga (`https://dіchvucong.gov.vn/hoso`), cả 3 mô hình cơ sở đều bị lừa để lọt, duy nhất Mô hình Lai của SafeLink VN chặn được. Đồng thời, sau khi tinh chỉnh bỏ phạt từ `"login"` trên cổng ngân hàng HTTPS thật (`portal.vietcombank.com.vn/login`), điểm cảnh báo nhầm đã giảm từ `93,8%` xuống còn `73,1%` một cách minh bạch không dùng mẹo danh sách trắng cứng.

---

## Phần 4 — Tự kiểm chứng lại ngay trên Dashboard `http://127.0.0.1:5000/pipeline-lab`

| Bạn muốn tận mắt xem phần nào? | Làm ngay thao tác này trên Dashboard |
| :--- | :--- |
| Xem dữ liệu thật & bẫy `https://` | **Bước 1:** Xem 3 thẻ đầu trang và biểu đồ so sánh độ cân bằng. |
| Xem tác hại chia đề ngẫu nhiên 80/20 | **Bước 2:** Bấm **"Thử xáo trộn lần khác"** nhìn đường nét đứt đỏ về `0%` lọt đề. |
| Xem máy chuyển 1 đường link thành Bảng số tức thì | **Bước 3:** Chọn mẫu **Giả chữ 'о' tiếng Nga** rồi gõ sửa trực tiếp vào ô link. |
| Xem máy tự học từ Bảng số + Nhãn | **Bước 4:** Bấm lần lượt cả **3 nút thí nghiệm** rồi đối chiếu bảng cuối trang. |
| Xem 2 ngưỡng thận trọng dịch chuyển | **Bước 5:** Kéo thanh sai sót (`2% ↔ 10%`) và kéo thanh điểm thử (`0% → 100%`). |
| Xem kết quả trên link tương lai & 6 chiêu ngụy trang | **Bước 6:** Xem biểu đồ cột ngang và 6 thẻ đối kháng. |
