# Giáo trình Kiến thức Nền tảng về AI qua Bài toán SafeLink VN
*(Đi từ bức tranh tổng quát đến bản chất toán học – thực nghiệm, lấy trực tiếp dữ liệu và phép tính thật của SafeLink VN làm ví dụ xuyên suốt cho học sinh THPT)*

---

## Bản đồ 6 chặng kiến thức

| Chặng | Câu hỏi cốt lõi cần nắm | Thực hành tương ứng trên `/pipeline-lab` |
| :---: | :--- | :--- |
| **1** | Tại sao cần AI thay cho luật cứng `if-else`, và giới hạn của bài toán là gì? | Tổng quan trang chủ & Bước 1 |
| **2** | Thế nào là dữ liệu "sạch", bẫy "học tủ" và "lọt đề thi"? | Bước 1 & Bước 2 |
| **3** | Làm sao biến một chuỗi chữ URL thành con số để máy tính đọc được? | Bước 3 |
| **4** | Bên trong "bộ não" Cây quyết định, Rừng ngẫu nhiên và Mô hình Lai hoạt động ra sao? | Bước 4 |
| **5** | Vì sao AI giỏi phải biết "ngập ngừng" ở những ca mập mờ? | Bước 5 |
| **6** | Đo độ giỏi thật của AI bằng thước đo nào để không tự đánh lừa mình? | Bước 6 |

---

## Chặng 1 — Bức tranh tổng quát: Từ luật cứng đến Học máy có giám sát

### 1.1. Hai cách dạy máy phát hiện link lừa đảo
* **Trực giác đời thường:** Hãy hình dung bạn giao cho bảo vệ cổng trường một tờ giấy ghi 5 dấu hiệu cố định: *"Ai đi cổng sau, hoặc không mặc áo khoác xanh, thì chặn lại"*. Chỉ hôm sau, kẻ gian mặc đúng áo xanh đi cổng chính là lọt qua ngay; ngược lại, học sinh quên áo khoác sẽ bị chặn nhầm liên tục. Cách làm đó gọi là **lập trình theo luật cứng** (*Rule-based / If-Else*).
* **Bản chất khoa học:**
  * Với **Lập trình truyền thống (Luật cứng)**, con người tự đặt điều kiện và trọng số cố định. Trong SafeLink VN, mô hình đối chứng đặt luật thủ công (`rule_based_baseline`) chỉ đạt điểm tổng hợp **`F1 = 0,2094`** trên kiểm định chéo — tức là bỏ sót hoặc báo nhầm rất nặng khi kẻ xấu đổi chiêu thức.
  * Với **Học máy có giám sát** (*Supervised Machine Learning*), thay vì viết tay từng câu lệnh `if`, ta đưa cho máy hàng chục nghìn ví dụ đã gắn nhãn sẵn (`0` = an toàn, `1` = lừa đảo) để thuật toán **tự tìm ra mức độ quan trọng (trọng số) của từng dấu hiệu** sao cho tỷ lệ đoán sai nhỏ nhất. Nhờ vậy, mô hình lai đề xuất (`hybrid_vn_char_lr`) đạt **`F1 = 0,9097`** trên kiểm định chéo 5 lần và **`0,9329`** trên tập Việt Nam độc lập.

### 1.2. Định vị bài toán: Ngoại tuyến 100% và Phân tích thuần chuỗi URL
* **Ý nghĩa thiết kế:** SafeLink VN giải quyết bài toán **phân tích thuần chuỗi ký tự URL hoàn toàn ngoại tuyến** (`0` thư viện gọi mạng trên toàn bộ 7 tệp Python lõi, tiện ích trình duyệt không xin quyền mạng hay đọc lịch sử). Toàn bộ bộ não của mô hình khi xuất ra chỉ nặng **`81,0 KB`** và chạy mất dưới **`1 ms`** ngay trong trình duyệt.
* **Giới hạn cần chủ động thừa nhận:** Vì không gửi yêu cầu truy cập trang web đích, hệ thống **không nhìn thấy nội dung HTML bên trong** và **không tra cứu tuổi tên miền**. Do đó, nhãn *"Nguy cơ thấp theo cấu trúc chuỗi"* không bao giờ chứng minh trang web đó an toàn tuyệt đối mà đóng vai trò cảnh báo sớm kết hợp rèn kỹ năng tự kiểm tra cho người dùng.

---

## Chặng 2 — Nền móng Dữ liệu: Bẫy "Học tủ" và Bẫy "Lọt đề thi"

Một sai lầm phổ biến của người mới làm AI là nghĩ mô hình xịn sẽ tự thắng bất kể dữ liệu ra sao. Thực tế trong dự án SafeLink VN, **chất lượng dữ liệu quyết định tính trung thực của mọi kết quả phía sau**.

### 2.1. Bẫy "Học tủ" (*Shortcut Bias*)
* **Trực giác đời thường:** Nếu đề thi môn Sinh học năm nào cũng in chữ **in nghiêng** ở đáp án đúng, học sinh sẽ không cần học bài mà chỉ cần khoanh dòng chữ nghiêng vẫn được điểm 10 — nhưng ra kỳ thi thật sẽ trượt ngay. AI cũng vậy: nó rất giỏi tìm "đường tắt" dễ dãi trong dữ liệu.
* **Ví dụ thật trong SafeLink VN:** Khi kiểm toán bộ dữ liệu quốc tế nổi tiếng **`PhiUSIIL` (235.000 URL)**, nhóm phát hiện **100% link an toàn đều bắt đầu bằng `https://` và đều là trang chủ ngắn** (không có đường dẫn con), trong khi link lừa đảo lại dùng `http://` và có đường dẫn dài. Nếu đưa vào dạy, AI sẽ "học tủ" rằng hễ có `https://` là an toàn. Ngoài đời thật hiện nay, hơn nửa số trang lừa đảo cũng cài chứng chỉ `https://` miễn phí.
* **Cách SafeLink VN xử lý:** Loại bỏ hoàn toàn `PhiUSIIL` và xây dựng kho **`15.877` URL** học từ ba nguồn chuẩn minh bạch (`Hannousse 2021`, `PhishVN v3.1.1`, `OpenPhish`), giữ độ chênh lệch tỷ lệ HTTPS giữa hai lớp chỉ ở mức **`7,97%`** (`59,29%` ở link sạch so với `51,32%` ở link lừa đảo), buộc AI phải học cấu trúc tên miền thay vì bám vào giao thức.

### 2.2. Bẫy "Lọt đề thi" (*Data Leakage*) và cách chia theo Tên miền gốc (`eTLD+1`)
* **Trực giác đời thường:** Một trang lừa đảo thường sinh ra 50 đường link chỉ khác nhau ở phần đuôi (ví dụ `trang-xau.xyz/1`, `trang-xau.xyz/2`, ...). Nếu xáo trộn ngẫu nhiên 80% làm bài học và 20% làm đề thi, AI vừa học `trang-xau.xyz/1` ở tập học xong lại gặp `trang-xau.xyz/2` ở đề thi — chẳng khác nào học sinh học thuộc tên miền trong đề ôn rồi đi thi lại trúng đúng tên miền đó.
* **Bằng chứng thực đo trực tiếp (tại Bước 2 của `/pipeline-lab`):**
  * Khi chia ngẫu nhiên 80/20 (`seed = 42`) trên `15.877` URL: có tới **`638` tên miền gốc bị cắt đôi**, khiến **`1.532` dòng trong đề thi (`48,24%` tập thi thử)** bị lộ từ phần học (ví dụ `blogspot.com` có `310` link nằm bên học và `87` link lọt sang đề thi).
  * Khi dùng **chia nhóm phân tầng theo tên miền gốc đăng ký (`StratifiedGroupKFold` theo `eTLD+1`)** — nhận đúng hậu tố hai cấp của Việt Nam như `.com.vn`, `.gov.vn`, `.edu.vn` — số tên miền rò rỉ giữa phần học và phần thi giảm xuống **`0`** (`0%`). Tương tự, tập kiểm thử Việt Nam độc lập `vn_eval.csv` (`1.022` URL trên `700` miền) có đúng **`0` tên miền trùng** với `15.877` URL huấn luyện.

---

## Chặng 3 — Biểu diễn đường link thành con số (*Feature Engineering*)

Máy tính không "nhìn" chữ như mắt người mà chỉ tính toán trên các vectơ số học. SafeLink VN kết hợp hai cách nhìn song song để bổ trợ cho nhau:

### 3.1. Giải phẫu 4 mảnh và 24 đặc trưng có ý nghĩa con người
Trước tiên, hệ thống bóc tách URL thành 4 mảnh: **Giao thức** (`https`), **Phần phụ** (`portal`), **Tên miền chính `eTLD+1`** (`vietcombank.com.vn`), và **Đường dẫn + Tham số** (`/login`), sau đó đo **24 con số**:
1. **16 đặc trưng cấu trúc chung:** Độ dài đường link, độ dài tên miền, số dấu chấm, số dấu gạch nối, số chữ số, có dùng địa chỉ IP thay chữ không (`host_is_ip`), có ký tự `@` đánh lừa mắt không (`at_sign_count`), có dùng link rút gọn (`uses_shortener`) hay mã hóa quốc tế Punycode (`has_punycode`) không.
2. **8 đặc trưng ngữ cảnh Việt Nam và độ đo thông tin:**
   * `is_vn_official_tld`: Có thuộc hệ thống tên miền chính thức `.gov.vn` hoặc `.edu.vn` hay không.
   * `has_vn_suspicious_word`: Có chứa từ khóa tiếng Việt hay gặp trong tin nhắn lừa đảo (*xác minh, khóa tài khoản, VNeID, nhận thưởng...*) hay không.
   * `brand_in_host_wrong_domain` & `brand_in_path_with_action`: Tên ngân hàng hay cơ quan nhà nước Việt Nam xuất hiện trong một tên miền lạ không phải chủ sở hữu thật.
   * `fake_gov_edu_pattern`: Bắt kiểu giả dạng dùng dấu gạch nối như `dichvucong-gov-vn.info`.
   * **`brand_typosquat_similarity` & Phát hiện chữ đồng dạng (`Homoglyph`):** Đo mức tương đồng gần giống thương hiệu Việt. Ví dụ, chiêu **`v1etcombank`** (đổi số `1` thành `i`) cho độ tương đồng **`1,0` (`100%`)**; chiêu tinh vi hơn là giữ nguyên chữ nhìn giống hệt nhưng thay chữ `o` Latin bằng chữ **`о` tiếng Nga (`U+043E`)** trong `https://vietcоmbank.com.vn/login` — máy tính chuyển về mã quốc tế Punycode `xn--vietcmbank-ivi.com.vn` (`has_punycode = 1`) và dùng bảng quy đổi chữ đồng dạng để gắn cờ `has_homoglyph = true`, kéo xác suất cảnh báo lên **`99,92%`**.
   * **Độ lộn xộn ký tự (*Shannon Entropy*):** Đo bằng công thức $$H = -\sum_{c} p_c \log_2(p_c)$$. Một chuỗi tự nhiên như `truonghoc` lặp nhiều chữ cái nên $H$ vừa phải; chuỗi sinh tự động ngẫu nhiên kiểu `x8k9q2z` có $H$ rất cao.

### 3.2. Cắt mảnh ghép ký tự (*Char N-gram TF-IDF*) sau khi bỏ giao thức
* **Nguyên lý:** Hệ thống cắt bỏ tiền tố `http://` và `https://` để không lệ thuộc khóa bảo mật, rồi trượt cửa sổ lấy mọi cụm dài **3 đến 5 ký tự liên tiếp** (ví dụ từ `v1etcombank-login.xyz` tách thành `v1e`, `1et`, `.xy`, `xyz`, `/xa`, `xac`...).
* **Trọng số `TF-IDF`:** Cụm nào xuất hiện dày đặc trong một nhóm nhỏ link lừa đảo (như `xyz`, `v1e`, `c-g`, `nha`) sẽ được gán trọng số phân biệt cao hơn hẳn các cụm phổ thông xuất hiện khắp nơi (như `.co` hay `www`).

---

## Chặng 4 — Bên trong "bộ não" AI và Phép tính Zero-Blackbox

### 4.1. So sánh 3 họ mô hình trong SafeLink VN
1. **Cây quyết định (*Decision Tree*, `max_depth = 5`):** Học giống trò chơi hỏi–đáp liên tiếp (*"Độ lộn xộn tên miền có lớn hơn ngưỡng 2,59 không? Có chứa từ khóa OTP không?"*). Dễ đọc nhưng một cây đơn lẻ rất dễ học vẹt nếu đặt tầng quá sâu, trên thực tế chỉ đạt **`F1 = 0,7920`**.
2. **Rừng ngẫu nhiên (*Random Forest*, `150` cây bỏ phiếu):** Cho 150 cây mỗi cây học một phần mẫu và một phần dấu hiệu khác nhau rồi lấy số đông để giảm học vẹt, nâng kết quả lên **`F1 = 0,8386`**.
3. **Mô hình Lai tuyến tính (*Hybrid VN + Char N-gram Logistic Regression*):** Kết hợp chuẩn hóa `Z-score` của 24 đặc trưng Việt Nam với 3.000 mảnh ghép `Char N-gram` thông qua một phương trình hồi quy logistic duy nhất. Trên tập dữ liệu chuỗi URL thưa và giàu cụm ký tự, mô hình lai nhẹ này lại **vượt cả `Random Forest` lẫn `HistGradientBoosting` (`0,8437`) để đạt `F1 = 0,9097` (`PR-AUC = 0,9667`)** — đồng thời giữ được tính giải thích tuyệt đối.

### 4.2. Phép tính Zero-Blackbox: "Chiếc cân hai đĩa" minh bạch 100%
* **Trực giác đời thường:** Hãy tưởng tượng một chiếc cân hai đĩa có một **điểm xuất phát ban đầu** ($b$). Mỗi đặc trưng khi xuất hiện sẽ đặt thêm một quả cân lên đĩa **Lừa đảo** (số dương $+$) hoặc đĩa **An toàn** (số âm $-$). Cuối cùng, tổng trọng lượng nghiêng về bên nào sẽ quyết định xác suất.
* **Công thức toán học chính xác đang chạy trong hệ thống:**
  $$\text{Điểm cân } z = b + \sum_{i=1}^{24} w_i \cdot \underbrace{\frac{x_i - \mu_i}{\sigma_i}}_{Z\text{-score}_i} + \sum_{k} c_k \cdot \text{tfidf}_k \qquad \Longrightarrow \qquad P = \frac{1}{1 + e^{-z}}$$
  Trong đó: $\mu_i, \sigma_i$ là trung bình và độ lệch chuẩn của đặc trưng thứ $i$ trên tập học; phép tính $\frac{x_i - \mu_i}{\sigma_i}$ gọi là chuẩn hóa **Z-score** để mọi đại lượng (độ dài 80 ký tự hay cờ nhị phân 0/1) quy về cùng đơn vị độ lệch chuẩn trước khi nhân trọng số $w_i$. Hàm **Sigmoid** $P = \frac{1}{1+e^{-z}}$ ép tổng điểm $z \in (-\infty, +\infty)$ về xác suất $P \in (0\%, 100\%)$.

### 4.3. Hai ví dụ cộng số thật song song trên bài toán gốc
* **Ví dụ 1 — Đường link an toàn: `https://dichvucong.gov.vn/p/home/dvc-trang-chu.html`**
  * Điểm gốc: $b = +1,3789$
  * Tổng 24 đặc trưng số: **`-5,4415`** *(riêng đặc trưng `is_vn_official_tld = 1` đã kéo mạnh về phía an toàn **`-4,5601`**)*
  * Tổng các mảnh ký tự `Char N-gram` (48 cụm): **`-1,8057`**
  * Cộng dồn: $z = +1,3789 - 5,4415 - 1,8057 = -5,8683 \implies P = \frac{1}{1 + e^{5,8683}} \approx \mathbf{0,28\%}$ → **An toàn**.
* **Ví dụ 2 — Đường link lừa đảo: `http://v1etcombank-login.xyz/xacminh`**
  * Điểm gốc: $b = +1,3789$
  * Tổng 24 đặc trưng số: **`+5,653`** *(trong đó tên thương hiệu trên miền lạ `+2,0893`, từ khóa nhạy cảm `+1,5223`, từ khóa lừa đảo tiếng Việt `+1,3237`)*
  * Tổng các mảnh ký tự `Char N-gram` (28 cụm, nổi bật cụm `xyz` `+0,3373`): **`+1,151`**
  * Cộng dồn: $z = +1,3789 + 5,653 + 1,151 = +8,182 \implies P = \frac{1}{1 + e^{-8,182}} \approx \mathbf{99,97\%}$ → **Nguy cơ cao**.

> **Ghi chú:** Sai số giữa xác suất cộng tay từng thành phần và xác suất của mô hình chỉ vào khoảng `~10⁻¹⁸`, hoàn toàn không dùng mô hình phụ nào đoán thay cho mô hình gốc. Bên cạnh đó, **Cây thay thế (*Surrogate Decision Tree*)** được huấn luyện bắt chước theo dự đoán của mô hình lai (độ trung thực **`77,3%`**) để in thêm các câu luật *"Vì sao vượt ngưỡng..."* cho học sinh dễ đọc.

---

## Chặng 5 — Ra quyết định thận trọng: Split Conformal & Sự trung thực với link rút gọn

### 5.1. Khi nào AI nên biết "ngập ngừng" (*Split Conformal Prediction*)?
* **Trực giác đời thường:** Một bác sĩ đọc phim X-quang nếu thấy 98% bình thường thì kết luận an toàn; thấy 98% khối u rõ thì báo động; nhưng nếu phim chụp bị mờ nhòe 50/50 thì bác sĩ giỏi sẽ đề nghị **chụp lại hoặc hội chẩn thêm** chứ không đoán liều cho đủ chỉ tiêu.
* **Cách SafeLink VN tính 2 ranh giới thống kê ở độ tin cậy 95% (`α = 5%`):**
  Thay vì cắt đôi cứng nhắc tại mốc 50%, hệ thống lấy toàn bộ xác suất dự đoán ngoài mẫu (*Out-of-Fold*) từ 5-fold kiểm định chéo để xác định hai ngưỡng có bảo chứng cho từng lớp:
  * **Ngưỡng An toàn ($\tau_{\text{low}} = 36,95\%$):** Chỉ những link có điểm $\le 36,95\%$ mới được kết luận An toàn.
  * **Ngưỡng Nguy cơ cao ($\tau_{\text{high}} = 67,70\%$):** Từ $67,70\%$ trở lên mới kết luận Nguy cơ cao.
  * **Vùng Bất định (`Abstain` — ở giữa `36,95%` đến `67,70%`):** Chiếm **`10,7%`** ca nhập nhằng nhất; trên **`89,3%`** ca còn lại mà AI dám kết luận, **`F1`** tăng vọt từ `90,97%` lên **`94,42%`** (`Precision = 94,52%`, tỷ lệ báo nhầm chỉ còn **`5,50%`**).

### 5.2. Xử lý trung thực liên kết rút gọn (`https://bit.ly/3xAbCdE`)
Một đường link rút gọn sạch hay độc đều có chuỗi vỏ ngoài giống hệt nhau vì đích thật bị giấu sau máy chủ rút gọn. Dù điểm thô từ các mảnh chữ có thể vọt lên `0,9981`, SafeLink VN nhận diện **`26` dịch vụ rút gọn phổ biến + `2` tên miền rút gọn nội địa (`s.shopee.vn`, `shope.ee`)** để trả về mức **Cần kiểm tra thêm (`MEDIUM`)**, hướng dẫn người dùng tự xem trước đích thật (như thêm dấu `+` sau `bit.ly/...+`) thay vì báo nhầm toàn bộ link rút gọn của thầy cô hoặc ngân hàng.

---

## Chặng 6 — Thước đo khoa học & Quy trình kiểm chứng chuẩn KHKT

### 6.1. Vì sao không chỉ dùng phần trăm đoán đúng chung (*Accuracy*)?
Giả sử trong 100 đường link học sinh bấm mỗi ngày chỉ có 2 link lừa đảo. Một phần mềm "lười biếng" đoán bừa cả 100 link là An toàn vẫn đạt **98% Accuracy** nhưng vô dụng hoàn toàn vì để lọt 100% kẻ xấu! Do đó, SafeLink VN sử dụng **Ma trận 4 ô** và 4 thước đo chuẩn:
* **Ẩn dụ chuông báo cháy:**
  * **Báo đúng cháy (`TP`)** & **Im lặng đúng lúc (`TN`)**: Hệ thống làm tốt.
  * **Báo cháy giả (`FP` — *False Positive*):** Link sạch bị gắn nhầm cảnh báo, gây phiền người dùng.
  * **Cháy thật mà không kêu (`FN` — *False Negative*):** Bỏ lọt link lừa đảo, gây thiệt hại thật.
* **4 chỉ số đọc kết quả (số liệu thật trên tập `vn_eval.csv`):**
  * **Độ tin khi báo động (*Precision* = `97,04%`):** Trong 100 lần AI hú còi báo lừa đảo, có tới 97 lần bắt trúng thật (chỉ `14` ca báo nhầm trên `511` link sạch).
  * **Tỷ lệ vớt hết link xấu (*Recall* = `89,82%`):** Trong `511` link lừa đảo thật, bắt được `459` link.
  * **Điểm cân bằng hài hòa (*F1-score* = `93,29%`):** Trung bình điều hòa giữa Precision và Recall — nếu một bên tụt xuống 0 thì F1 tụt theo ngay, không cho phép gian lận.
  * **`PR-AUC` (`0,9831`) & `Recall @ 5% FPR` (`82,94%`):** Cho biết khi **khóa cứng tỷ lệ báo nhầm không quá 5%**, hệ thống vẫn bắt trúng được **`82,94%`** toàn bộ các ca lừa đảo.

### 6.2. Bốn bằng chứng then chốt khẳng định giá trị đề tài
1. **Thí nghiệm cắt bỏ (*Ablation 16 → 24 đặc trưng*):** Chứng minh khi thêm 8 đặc trưng ngữ cảnh Việt Nam, hiệu năng tăng thêm `+1,42%` F1 trên Cây quyết định và `+0,97%` trên Rừng ngẫu nhiên.
2. **Thử thách trượt thời gian (*Temporal Drift*, học `≤ 2022` trên `13.836` link → thi `≥ 2023` trên `2.689` link / `1.645` miền chưa từng thấy):** Cây quyết định tụt sâu xuống **`49,77%`** F1 và Rừng ngẫu nhiên còn **`64,82%`**, trong khi mô hình lai giữ được **`83,43%`** (`PR-AUC = 0,8873`), chứng tỏ đặc trưng Việt Nam và mảnh chữ thích nghi tốt với tên miền lừa đảo thế hệ mới.
3. **Bộ kiểm thử đối kháng (*Adversarial Suite*, `6/6`):** Chặn trọn vẹn 6 tình huống ngụy trang phức tạp; đặc biệt ở ca giả mạo **`https://dіchvucong.gov.vn/hoso`** dùng chữ `'і'` tiếng Nga, **cả 3 mô hình cơ sở đều để lọt lưới (`0`), duy nhất mô hình lai của SafeLink VN chặn được (`1`)**. Đồng thời, việc tách từ khóa `"login"` khỏi cổng ngân hàng HTTPS hợp lệ giúp kéo điểm báo nhầm của `https://portal.vietcombank.com.vn/login` từ `93,8%` xuống còn `73,06%` một cách minh bạch không dùng mẹo danh sách trắng cứng *(vẫn tiếp tục cải thiện bằng việc bổ sung thêm mẫu đăng nhập `.com.vn` hợp lệ ở bản dữ liệu tiếp theo)*.
4. **Hiệu quả thực tế trên con người (*User Study A/B*):** Một sản phẩm AI giáo dục không chỉ cần điểm `F1` của máy mà cần chứng minh công cụ giải thích *Zero-Blackbox* thực sự giúp **học sinh nâng khả năng tự nhận diện link lạ sau khi tắt công cụ (*Skill Retention*)** và **biết cảnh giác kiểm tra lại ở vùng *Abstain* (*Appropriate Trust Calibration*)** — quy trình đo cụ thể đã có sẵn trong sổ tay thực nghiệm người dùng đi kèm dự án.

---

## Bảng liên kết Lý thuyết ↔ Thực hành trên `http://127.0.0.1:5000/pipeline-lab`

| Kiến thức vừa đọc | Bạn bấm vào đâu trên Dashboard để thấy bằng chứng sống? |
| :--- | :--- |
| Thiên lệch `PhiUSIIL` vs cân bằng HTTPS `SafeLink VN` | **Bước 1:** Xem biểu đồ cột ngang & lọc bảng dữ liệu thật. |
| Tác hại chia ngẫu nhiên 80/20 vs gom theo `eTLD+1` | **Bước 2:** Bấm **"Thử xáo trộn lần khác"** nhìn dòng chảy cắt đôi `638` trang web tụt về `0`. |
| Giải phẫu 4 mảnh, chữ Nga Homoglyph & mảnh chữ 3–5 ký tự | **Bước 3:** Chọn nút **Giả chữ 'о' tiếng Nga** rồi gõ sửa trực tiếp ngay trong ô nhập. |
| So sánh Cây quyết định sâu (học vẹt) vs Mô hình Lai & Ablation | **Bước 4:** Bấm chạy tuần tự cả 3 nút thí nghiệm gợi ý và xem bảng đối chiếu cuối trang. |
| Dịch chuyển 2 ranh giới *Split Conformal* khi đổi `α` | **Bước 5:** Kéo thanh sai sót `2% ↔ 10%` và kéo thanh điểm link qua vùng vàng. |
| Giữ phong độ khi gặp link tương lai & 6 chiêu ngụy trang | **Bước 6:** Xem biểu đồ cột ngang `≤ 2022 → ≥ 2023` và 6 thẻ đối kháng. |
