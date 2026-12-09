# Giáo trình Kiến thức Nền tảng về AI qua Bài toán SafeLink VN
*(Ngắn gọn, dễ hiểu cho học sinh THPT — đi từ bài toán thực tế đến nguyên lý lõi, lấy chính số liệu thật của SafeLink VN làm ví dụ)*

---

## Mở đầu — Bài toán tổng quan & Vấn đề cần giải quyết

### 1. Thực trạng ngoài đời
Hằng ngày, người dùng nhận rất nhiều đường link lạ qua SMS, Zalo hoặc mã QR giả danh ngân hàng, ví điện tử và dịch vụ công (`VNeID`). Kẻ lừa đảo liên tục đổi tên miền mới, dùng link rút gọn (`bit.ly`) hoặc đánh tráo ký tự gần giống hệt (như đổi số `1` thành `i` trong `v1etcombank`, hay đổi chữ `o` thành chữ `о` tiếng Nga). Cả mắt thường lẫn danh sách chặn link cũ đều dễ bị qua mặt.

### 2. Bài toán cần giải quyết (Input → Yêu cầu → Output)
- **Đầu vào:** Một chuỗi đường link, đoạn tin nhắn SMS hoặc ảnh mã QR **ngay trước khi người dùng bấm vào**.
- **3 yêu cầu bắt buộc để dùng an toàn và giáo dục được con người:**
  1. **Ngoại tuyến 100%:** Không gửi đường link ra mạng, không mở trang đích (`0` kết nối mạng).
  2. **Nhẹ và tức thì:** Phải chạy gọn trong trình duyệt (`81,0 KB`, mất `< 1 ms`).
  3. **Không "hộp đen":** Không chỉ phán "nguy hiểm" chung chung mà phải chỉ rõ từng chữ cái, từng dấu hiệu nào làm điểm tăng hay giảm để học sinh hiểu và tự học theo.
- **Đầu ra:** 3 mức kết luận trung thực (**An toàn** · **Cần xem lại** · **Nguy cơ cao**) kèm hình giải phẫu tên miền và phép cộng điểm minh bạch.

### 3. Sơ đồ giải pháp trong 1 dòng
`Đường link thô` → `Tách 4 mảnh + 24 dấu hiệu VN & mảnh chữ` → `Cộng điểm minh bạch` → `So 2 mốc thận trọng` → `Kết luận + Giải thích tiếng Việt`

---

## Bản đồ 6 chặng kiến thức

| Chặng | Trọng tâm dễ nhớ | Thực hành trên `/pipeline-lab` |
| :---: | :--- | :--- |
| **1** | Vì sao phải dùng AI thay luật cứng `if-else`? | Bước 1 |
| **2** | Dữ liệu "sạch": Tránh bẫy "học tủ" & "lọt đề thi" | Bước 1 & Bước 2 |
| **3** | Biến đường link thành 24 con số & mảnh ghép chữ | Bước 3 |
| **4** | Bộ não AI cộng điểm thế nào (Zero-Blackbox)? | Bước 4 |
| **5** | Vì sao AI cần biết "ngập ngừng" khi gặp ca khó? | Bước 5 |
| **6** | Đo sức thật của AI chuẩn KHKT (không nhìn điểm ảo) | Bước 6 |

---

## Chặng 1 — Vì sao cần AI thay luật cứng `if-else`?

- **Luật cứng (lập trình thủ công):** Nếu tự viết mấy câu lệnh kiểu *"hễ có chữ `login` hoặc thiếu `https` thì chặn"*, kẻ xấu đổi cách viết một chút là lọt, còn trang ngân hàng thật có chữ `login` lại bị báo nhầm. Trong thử nghiệm đối chứng, bộ luật viết tay (`rule_based_baseline`) chỉ đạt **`F1 = 0,2094`**.
- **Học máy có giám sát (AI):** Đưa hàng chục nghìn link đã gắn nhãn (`0` = an toàn, `1` = lừa đảo) để máy **tự học mức nặng – nhẹ của từng dấu hiệu**. Nhờ đó, mô hình lai đề xuất (`hybrid_vn_char_lr`) đạt **`F1 = 0,9097`** (kiểm định chéo) và **`0,9329`** (trên tập Việt Nam độc lập).
- **Giới hạn trung thực:** Vì 100% ngoại tuyến, AI chỉ đọc **bên ngoài chuỗi link**, không nhìn thấy nội dung HTML bên trong trang web. Kết luận "an toàn" chỉ mang tính hỗ trợ cảnh báo sớm.

---

## Chặng 2 — Dữ liệu sạch: Tránh bẫy "Học tủ" và "Lọt đề thi"

1. **Bẫy "Học tủ" (*Shortcut Bias*):**
   - Trong bộ dữ liệu nổi tiếng **`PhiUSIIL` (235.000 URL)**, **100% link sạch dùng `https://` và đều là trang chủ ngắn**. AI học bộ này sẽ "học tủ" cứ thấy `https://` là an toàn — rất nguy hiểm vì hơn nửa số trang lừa đảo hiện nay cũng dùng `https://`.
   - **Cách làm đúng:** SafeLink VN loại bỏ `PhiUSIIL`, gộp **`15.877` URL** từ 3 nguồn chuẩn (`Hannousse 2021`, `PhishVN v3.1.1`, `OpenPhish`), giữ độ chênh lệch HTTPS giữa hai lớp chỉ còn **`7,97%`**.

2. **Bẫy "Lọt đề thi" (*Data Leakage*):**
   - Một trang lừa đảo thường sinh hàng chục link chỉ khác phần đuôi. Nếu chia ngẫu nhiên 80/20, cùng một tên miền xuất hiện ở cả bài học lẫn đề thi → AI "trúng tủ" điểm cao ảo.
   - **Bằng chứng thật:** Chia ngẫu nhiên (`seed = 42`) trên `15.877` URL làm rò rỉ **`638` tên miền** (**`48,24%`** đề thi bị lộ, như `blogspot.com` có 310 link học và 87 link lọt sang thi). Khi gom gọn theo **tên miền gốc (`eTLD+1`, nhận cả `.com.vn`, `.gov.vn`, `.edu.vn`)**, số rò rỉ về đúng **`0`**. Tập thi riêng Việt Nam `vn_eval.csv` (`1.022` URL) cũng có **`0` miền trùng** với tập học.

---

## Chặng 3 — Biến đường link thành con số để máy đọc

Máy tính tách link thành 4 mảnh (**Giao thức · Phần phụ · Tên miền chính · Đường dẫn**) rồi đo song song 2 thứ:

1. **24 dấu hiệu có nghĩa với con người:**
   - *16 dấu hiệu chung:* Độ dài link, độ dài tên miền, số dấu chấm/gạch nối/chữ số, có dùng địa chỉ IP không, có ký tự `@`, có dùng link rút gọn, có mã hóa quốc tế không.
   - *8 dấu hiệu Việt Nam:* Có đuôi `.gov.vn` / `.edu.vn`, có từ khóa lừa đảo tiếng Việt (*xác minh, VNeID, nhận thưởng...*), có nhét tên ngân hàng vào tên miền lạ, có giống tên thương hiệu Việt không, và độ lộn xộn ký tự (*Shannon Entropy* $$H = -\sum p_c \log_2 p_c$$ — chuỗi sinh máy móc như `x8k9q2` có $H$ rất cao).
   - **Ví dụ bắt giả mạo tinh vi:** Link `https://vietcоmbank.com.vn/login` thay chữ `o` thường bằng chữ **`о` tiếng Nga (`U+043E`)**. Máy đổi sang mã quốc tế `xn--vietcmbank-ivi.com.vn`, đồng thời bảng chữ đồng dạng phát hiện giả thương hiệu `100%` và đẩy cảnh báo lên **`99,92%`**.

2. **Cắt mảnh ghép chữ cái (*Char N-gram TF-IDF*):**
   - Máy cắt bỏ `http://` và `https://` để không nhìn khóa bảo mật, rồi cắt chuỗi thành các mảnh 3–5 chữ cái (từ `v1etcombank-login.xyz` ra `v1e`, `1et`, `.xy`, `xyz`...). Các mảnh đặc trưng của nhóm lừa đảo (như `xyz`, `v1e`) được chấm trọng số cao hơn hẳn cụm phổ thông.

---

## Chặng 4 — Bên trong "bộ não" AI & Phép cộng Zero-Blackbox

1. **Chọn mô hình nào?**
   - **Cây quyết định (`0,7920`):** Hỏi từng câu theo tầng, dễ học thuộc bài cũ nếu quá sâu.
   - **Rừng ngẫu nhiên (`0,8386`):** 150 cây cùng bỏ phiếu nên bớt học vẹt hơn.
   - **Mô hình Lai tuyến tính (`0,9097`):** Kết hợp 24 dấu hiệu đã chuẩn hóa với 3.000 mảnh chữ bằng **1 phép cộng tuyến tính duy nhất** — vừa chính xác nhất (vượt cả `HistGradientBoosting` `0,8437`), vừa nhẹ `81,0 KB` và giải thích được từng con số.

2. **Ẩn dụ "Chiếc cân hai đĩa":**
   Từ điểm xuất phát $b$, mỗi dấu hiệu và mảnh chữ đặt quả cân vào đĩa **An toàn ($-$)** hay đĩa **Lừa đảo ($+$)** để ra tổng điểm $z$, sau đó đi qua hàm cong **Sigmoid** ép về phần trăm $0\% \to 100\%$:
   $$z = b + \sum_{i=1}^{24} w_i \cdot \frac{x_i - \mu_i}{\sigma_i} + \sum_k c_k \cdot \text{tfidf}_k \quad \longrightarrow \quad P = \frac{1}{1 + e^{-z}}$$

3. **2 ví dụ cộng số thật trên SafeLink VN:**
   - **Link an toàn (`https://dichvucong.gov.vn/p/home/dvc-trang-chu.html`):**
     Điểm gốc `+1,3789` + 24 dấu hiệu `-5,4415` *(riêng đuôi `.gov.vn` kéo **`-4,5601`**)* + Mảnh chữ `-1,8057` = $z = -5,8683 \implies \mathbf{0,28\%}$ (**An toàn**).
   - **Link lừa đảo (`http://v1etcombank-login.xyz/xacminh`):**
     Điểm gốc `+1,3789` + 24 dấu hiệu `+5,653` *(nhét tên ngân hàng vào miền lạ `+2,0893`, từ khóa nhạy cảm `+1,5223`, từ tiếng Việt `+1,3237`)* + Mảnh chữ `+1,151` = $z = +8,182 \implies \mathbf{99,97\%}$ (**Nguy cơ cao**).
   *(Ngoài ra, một Cây thay thế đi kèm học theo dự đoán mô hình lai với độ khớp `77,3%` để viết thành câu giải thích tiếng Việt tự nhiên).*

---

## Chặng 5 — Ra quyết định thận trọng & Trung thực với link rút gọn

- **Khi nào AI nên ngập ngừng (*Split Conformal*, độ tin cậy `95%`)?**
  Giống bác sĩ thấy phim chụp bị mờ thì đề nghị kiểm tra kỹ chứ không đoán mò, thay vì cắt đôi cứng ở `50%`, SafeLink VN đặt 2 ranh giới từ dữ liệu kiểm định chéo:
  - **$\le 36,95\%$:** Kết luận **An toàn**.
  - **$\ge 67,70\%$:** Kết luận **Nguy cơ cao**.
  - **Ở giữa (`36,95% – 67,70%`):** Đưa **`10,7%`** ca mập mờ vào vùng **Cần xem lại (`Abstain`)**. Nhờ biết từ chối đoán liều, trên **`89,3%`** ca đã kết luận, độ chính xác **`F1`** tăng lên **`94,42%`** (`Precision = 94,52%`).
- **Với link rút gọn (`https://bit.ly/3xAbCdE`):** Vì đích thật bị giấu sau tên miền trung gian, dù điểm chuỗi thô là `99,81%`, hệ thống nhận diện `26` dịch vụ rút gọn + `2` host riêng (`s.shopee.vn`, `shope.ee`) để chủ động báo **Cần kiểm tra thêm**, nhắc người dùng xem trước đích (như thêm `+` sau `bit.ly/...+`) thay vì báo nhầm link sạch của trường lớp.

---

## Chặng 6 — Đo độ giỏi thật của AI chuẩn KHKT

1. **Không nhìn mỗi `Accuracy`:** Nếu 100 link chỉ có 2 link xấu, đoán bừa "tất cả an toàn" vẫn được 98% nhưng lọt sạch kẻ gian. Do đó phải nhìn **4 chỉ số trên tập thi Việt Nam độc lập (`vn_eval.csv`)**:
   - **Precision (`97,04%`):** Trong 100 lần báo xấu, trúng thật 97 lần (chỉ báo nhầm 14 trên 511 link sạch).
   - **Recall (`89,82%`):** Trong 511 link lừa đảo thật, bắt được 459 link.
   - **F1 (`93,29%`):** Điểm trung bình hài hòa, ép cả hai chỉ số trên đều phải cao.
   - **PR-AUC (`0,9831`) & Recall@5%FPR (`82,94%`):** Nếu khống chế chỉ được báo nhầm tối đa 5%, vẫn bắt trúng `82,94%` link xấu.

2. **4 phép kiểm chứng giá trị thực chất:**
   - **Cắt bỏ (*Ablation 16 → 24*):** Thêm 8 dấu hiệu tiếng Việt giúp tăng điểm rõ rệt trên các mô hình bảng (`+1,42%` cho Cây quyết định).
   - **Trượt thời gian (*Temporal Drift*, học `≤ 2022` → thi link mới `≥ 2023`):** Cây quyết định tụt xuống **`49,77%`** F1, Rừng ngẫu nhiên còn **`64,82%`**, riêng mô hình lai giữ vững **`83,43%`**.
   - **Đối kháng (`Adversarial 6/6`):** Chặn trọn 6 chiêu ngụy trang; riêng ca `dіchvucong.gov.vn/hoso` dùng chữ `'і'` Nga **chỉ có mô hình lai chặn được** (cả 3 mô hình cơ sở đều lọt). Đồng thời bỏ phạt từ `"login"` trên cổng ngân hàng HTTPS hợp lệ giúp `portal.vietcombank.com.vn/login` giảm báo nhầm từ `93,8%` xuống `73,06%`.
   - **Tác động lên con người (*User Study A/B*):** Thử nghiệm trên học sinh THPT để đo xem giao diện giải thích *Zero-Blackbox* có giúp học sinh tự giỏi lên sau khi tắt công cụ (*Skill Retention*) và biết cẩn trọng ở vùng vàng (*Trust Calibration*) hay không.
