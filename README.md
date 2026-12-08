# SafeLink VN — bộ khởi đầu

**Đề tài dự kiến:** SafeLink VN — Hệ thống hỗ trợ nhận diện nguy cơ lừa đảo của URL bằng đặc trưng chuỗi và học máy, giải thích kết quả bằng tiếng Việt.

**Trạng thái:** Bản khởi đầu để học và hoàn thiện. Chưa có dữ liệu nghiên cứu, chưa có kết quả thử nghiệm, chưa được nhà trường phê duyệt. Người thực hiện và giáo viên hướng dẫn cần được điền bằng thông tin thật.

## An toàn và phạm vi

- Ứng dụng chỉ đọc chuỗi URL và trích đặc trưng. Mã nguồn không gửi yêu cầu HTTP, không mở, không tải nội dung và không chuyển hướng tới URL được nhập.
- Mô hình chưa tồn tại cho đến khi người học chuẩn bị dữ liệu có nhãn, ghi nguồn rõ ràng và chạy bước huấn luyện.
- Nhãn “nguy cơ thấp” không chứng minh trang web an toàn. URL-only không nhìn thấy nội dung trang, chuyển hướng, tuổi tên miền hay chứng chỉ.
- Không dùng dữ liệu mẫu tự tạo làm bằng chứng thực nghiệm. Không điền số liệu dự đoán vào báo cáo.
- Dữ liệu URL đầu vào không được ghi vào nhật ký ứng dụng. Không đưa URL có chứa mã truy cập, thông tin cá nhân hoặc thông tin đăng nhập vào biểu mẫu.

## Cấu trúc thư mục

```text
SafeLinkVN_Starter/
  app.py                    Flask UI/API chạy cục bộ
  feature_extraction.py     Đặc trưng URL, không truy cập mạng
  train_model.py            Huấn luyện cây quyết định và lưu số liệu đánh giá
  requirements.txt          Thư viện cần cài trong môi trường riêng
  templates/index.html      Giao diện tiếng Việt
  static/style.css          Kiểu trình bày
  data/urls_template.csv    Chỉ có hàng tiêu đề, chưa có dữ liệu
  data/PROVENANCE.md        Ghi nguồn, quyền dùng, cách chọn mẫu
  research_log_template.md Nhật ký nghiên cứu theo nội dung cần ghi
  ai_use_template.md       Bản nháp kê khai AI/công nghệ số và prompt log
```

## Bắt đầu từng bước trên Windows PowerShell

1. Cài Python 3 từ nguồn chính thức và mở PowerShell tại thư mục dự án. Ghi lại phiên bản Python đã cài.
2. Tạo môi trường riêng: `python -m venv .venv`.
3. Cài thư viện vào môi trường đó: `./.venv/Scripts/python.exe -m pip install -r requirements.txt`.
4. Chuẩn bị dữ liệu được phép sử dụng. Mỗi dòng cần có `url`, `label`, `source`, `source_date`; quy ước nhãn là `1` = phishing và `0` = benign. Ghi nguồn/giấy phép/cách chọn mẫu vào `data/PROVENANCE.md`. Chỉ dùng URL như dữ liệu dạng văn bản; không truy cập chúng.
5. Lưu bản dữ liệu làm việc tại `data/urls.csv` (không đưa dữ liệu nhạy cảm vào Git hoặc gói nộp). Tệp `urls_template.csv` hiện chỉ là tiêu đề, nên lệnh huấn luyện sẽ dừng cho đến khi có dữ liệu thật, đã kiểm tra nguồn.
6. Chạy `./.venv/Scripts/python.exe train_model.py`. Chương trình tạo `model.joblib` và `reports/latest_evaluation.json`; các số trong báo cáo là kết quả thực tế của chính lần chạy đó. Lưu lại phiên bản dữ liệu, lệnh chạy, ngày chạy và ảnh/chứng cứ trong nhật ký.
7. Chạy website cục bộ: `./.venv/Scripts/python.exe app.py`, rồi mở trình duyệt tại `http://127.0.0.1:5000`. Đây là địa chỉ máy cục bộ; ứng dụng không đi tới URL mà bạn nhập trong ô phân tích.

Nếu muốn kích hoạt môi trường trong PowerShell, chạy `./.venv/Scripts/Activate.ps1`; cũng có thể gọi Python trực tiếp như các bước trên.

## Cách thiết kế phép đánh giá

Tập kiểm tra được tách theo **hostname chính xác** để cùng một hostname không xuất hiện cả ở tập huấn luyện và tập kiểm tra. Việc này giảm rò rỉ do trùng máy chủ nhưng không bảo đảm các tên miền con hoặc tên miền liên quan đã được gom đúng cùng một tổ chức. Ghi hạn chế này trong báo cáo.

Chương trình báo precision, recall, F1 cho lớp phishing, balanced accuracy, ma trận nhầm lẫn, số URL và số hostname mỗi tập, đồng thời so sánh với đường cơ sở dự đoán lớp phổ biến nhất trong tập huấn luyện. Không xem accuracy đơn lẻ là đủ. Không điều chỉnh mô hình dựa trên tập kiểm tra rồi tiếp tục gọi đó là kiểm tra độc lập.

Giải thích trên trang kết quả là các nhánh mà cây quyết định đã đi qua và các dấu hiệu cấu trúc có thể đọc được. Đây không phải bằng chứng trang web có ý đồ xấu. Luôn giữ cảnh báo giới hạn ở cạnh kết quả.

## Việc cần xác nhận với trường trước khi làm nghiên cứu

- Nộp đăng ký trực tuyến trước **17:00 ngày 07/12/2026**. Kế hoạch trường yêu cầu tên dự án, lĩnh vực, học sinh, người hướng dẫn và thời gian thực hiện; người hướng dẫn hiện chưa được xác định. Hỏi GVCN/tổ chuyên môn/bộ phận Thư ký ngay cách ghi hoặc cập nhật người hướng dẫn. Không tự điền tên.
- Xin đúng biểu mẫu chính thức: Phiếu đăng ký (Mẫu trường/Phụ lục I), kế hoạch nghiên cứu (mục d2 Công văn 6409), đánh giá rủi ro Phụ lục IVa nếu được yêu cầu, cam kết liêm chính Phụ lục IVb, nhật ký/dữ liệu gốc Phụ lục V, kê khai AI Phụ lục VI, báo cáo IIIa/IIIb và poster VII. PDF kế hoạch chỉ viện dẫn các mẫu, không kèm đầy đủ biểu mẫu.
- Chờ Hiệu trưởng phê duyệt kế hoạch/rủi ro theo lịch 08–09/12 trước khi bắt đầu nghiên cứu cốt lõi. Hỏi trường ngay nếu không thể hoàn tất phê duyệt, dữ liệu có điều kiện sử dụng, hoặc lịch không đủ.
- Hoàn thiện hồ sơ ký đủ trước hạn **17:00 ngày 20/12/2026**. Báo cáo kết quả tối đa 15 trang; tóm tắt tối đa 300 chữ. Poster PDF đúng 4 trang, không quá 20 MB. Các sản phẩm IIIa, IIIb và VII phải ẩn danh theo kế hoạch.

## Tệp biểu mẫu và liêm chính

- `research_log_template.md`: bản nháp nhật ký để chép thông tin vào Phụ lục V chính thức. GVCN hướng dẫn xác nhận ít nhất mỗi tháng; lịch này còn ngắn hơn một tháng nên xin hướng dẫn cách ký/xác nhận.
- `ai_use_template.md`: bản nháp kê khai để điền Phụ lục VI chính thức, kèm prompt log hoặc tóm tắt câu lệnh/phản hồi đã xóa thông tin nhận dạng.
- `data/PROVENANCE.md`: bằng chứng nguồn gốc và quyền dùng dữ liệu. Lưu bản gốc/ảnh chụp metadata và bản dữ liệu đã xử lý riêng.

## Không đưa vào hồ sơ ẩn danh

Không ghi tên trường, đơn vị dự thi, tên học sinh; không chèn biểu trưng, đường dẫn hoặc mã QR; không dùng ảnh thấy mặt hoặc nhận rõ mặt người trong báo cáo IIIa, tóm tắt IIIb, poster VII. Ghi chú nguồn dưới hình, bảng, đồ thị. Phiếu đăng ký và các cam kết có thể cần thông tin định danh theo mẫu chính thức; không áp dụng quy tắc ẩn danh cho các biểu mẫu hành chính đó.

