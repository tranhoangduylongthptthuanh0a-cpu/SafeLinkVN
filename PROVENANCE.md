# Hồ sơ nguồn gốc dữ liệu (điền trước khi huấn luyện)

Tệp dữ liệu làm việc `urls.csv` chưa được cung cấp trong bộ khởi đầu. Không tự điền dữ liệu giả. Chỉ sử dụng bộ dữ liệu mà em có quyền dùng và có thể mô tả nguồn nhãn.

## Phiếu ghi cho từng nguồn

- Tên bộ dữ liệu/tổ chức phát hành:
- Địa chỉ trang mô tả bộ dữ liệu hoặc mã tài liệu (không phải URL nguy hiểm cần mở):
- Ngày tải/nhận và phiên bản:
- Giấy phép/điều kiện sử dụng, cách xác nhận:
- Cách nguồn gán nhãn phishing/benign:
- Các trường được giữ/bỏ và lý do:
- Số dòng nguồn ban đầu, số dòng bị loại, lý do loại:
- Quy tắc khử trùng lặp:
- Cách bảo vệ dữ liệu nhạy cảm:
- Tên tệp gốc, mã băm (nếu biết), nơi lưu bản chỉ đọc:
- Người kiểm tra nguồn và ngày kiểm tra:

## Quy tắc tạo `urls.csv`

Mỗi dòng phải có URL dạng văn bản, nhãn `1` cho phishing hoặc `0` cho benign, tên nguồn và ngày nguồn. Không gọi HTTP/HTTPS đến các URL. Không truy cập để “xác nhận” nhãn. Không nhập token, URL đặt lại mật khẩu, mã phiên hoặc thông tin nhận dạng cá nhân. Lưu bản gốc tách biệt, không sửa đè; ghi lại mọi lọc và chuyển đổi.

Trước khi thu thập, tải hoặc xử lý dữ liệu, hỏi giáo viên hướng dẫn và tổ chuyên môn xem nguồn dữ liệu, giấy phép và phương pháp có được chấp nhận không. Nếu nguồn yêu cầu sử dụng API/dịch vụ có điều khoản riêng, phải đọc điều khoản và xin hướng dẫn trước.
