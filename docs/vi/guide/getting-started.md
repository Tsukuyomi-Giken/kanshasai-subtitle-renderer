# Bắt đầu nhanh

Trang này đi từ lúc tải về cho đến khi thấy phụ đề trong buổi diễn.

## Chuẩn bị

- Windows 64 bit và ứng dụng VRChat cho Windows.
- Tệp phụ đề của riêng bạn: `.ass`, `.ssa`, `.srt` hoặc `.vtt`, yêu cầu xem [Định dạng tệp phụ đề](../reference/web-console.md#định-dạng-tệp-phụ-đề).

Không cần cài Python, cũng không cần quyền quản trị viên.

## Tải về và giải nén

Tải `kanshasai-subtitle-renderer@<phiên bản>-windows-x64.7z` từ [GitHub Releases](https://github.com/Tsukuyomi-Giken/kanshasai-subtitle-renderer/releases), dùng 7-Zip hoặc công cụ khác hỗ trợ 7z để giải nén vào một thư mục thông thường, ví dụ “Tải xuống”. Đừng đặt ở vị trí được bảo vệ như `C:\Program Files`, ở đó không lưu được cài đặt.

Sau khi giải nén sẽ có thư mục `kanshasai-subtitle-renderer`, nội dung bên trong xem [Các tệp trong gói phát hành](../reference/files.md#các-tệp-trong-gói-phát-hành).

## Khởi động

1. Bấm đúp `kanshasai-subtitle-renderer.exe`. Một cửa sổ lệnh sẽ xuất hiện, sau đó trình duyệt mở bảng điều khiển. Nếu không tự mở, hãy tự truy cập `http://127.0.0.1:17842/`.
2. Đừng đóng cửa sổ lệnh trước khi buổi diễn kết thúc, đóng rồi thì phụ đề cũng dừng. Trang bảng điều khiển thì có thể đóng.

Khi đang đeo kính VR, cũng có thể bấm biểu tượng Kanshasai Subtitle Renderer trên thanh dưới cùng của SteamVR để mở bảng điều khiển, xem [Dùng trong VR](../reference/web-console.md#dùng-trong-vr).

## Nhập phụ đề

1. Trong bảng điều khiển, bấm “Chọn tệp…” rồi chọn tệp phụ đề, có thể chọn nhiều tệp cùng lúc; cũng có thể kéo thẳng tệp vào “Nhập phụ đề”. Nếu phụ đề có kèm tệp phông chữ riêng, hãy chọn cả phụ đề và phông chữ cùng lúc, hoặc nhập thư mục hay tệp nén `.zip` chứa chúng. Không kèm phông chữ vẫn hiển thị được, xem [Phông chữ](../reference/web-console.md#phông-chữ).
2. Sau khi hiện “Đã nhập 1 bản phụ đề”, hãy kiểm tra trong “Đã phát hiện các phụ đề sau” rằng bản đang được chọn đúng là bản muốn xem. Khi có nhiều ngôn ngữ, có thể chỉ chọn một.

Khi nhập thất bại, hãy mở “Yêu cầu về tệp phụ đề” để đối chiếu kiểm tra, nguyên nhân cụ thể được ghi trong cửa sổ lệnh. Những tệp nào được sao chép, xem [Nhập phụ đề](../reference/web-console.md#nhập-phụ-đề).

## Xem buổi diễn

Trong VRChat, vào world Live Kanshasai và chờ buổi diễn bắt đầu. Lần đầu vào, VRChat sẽ tải world về trước.

Khi buổi diễn bắt đầu, phụ đề tự động xuất hiện:

- Khi chơi qua SteamVR, phụ đề ở trong tầm nhìn của kính VR, di chuyển theo đầu.
- Khi không chơi qua SteamVR, phụ đề ở trên cửa sổ VRChat, di chuyển theo cửa sổ, không ảnh hưởng đến thao tác chuột và bàn phím.

Trạng thái ở đầu bảng điều khiển sẽ lần lượt hiện “Đang chờ bạn vào world Live”, “Buổi diễn bắt đầu sau …” và “Buổi diễn đang diễn ra”. Ý nghĩa của từng trạng thái xem [Trạng thái](../reference/web-console.md#trạng-thái).

Nếu buổi diễn đã bắt đầu mà vẫn không có phụ đề, xem [Câu hỏi thường gặp](../reference/faq.md#buổi-diễn-đã-bắt-đầu-nhưng-không-có-phụ-đề).

## Suất diễn chính thức

Bấm “Về phần mềm này” ở cuối bảng điều khiển, mục “Suất diễn chính thức” liệt kê toàn bộ các suất theo múi giờ của máy tính bạn.

## Hiển thị trong OBS

Thêm một nguồn trình duyệt, địa chỉ điền `http://127.0.0.1:17842/subtitles?transparent=1`. Nếu bảng điều khiển đã đổi cổng, hãy đổi thành cổng của “Địa chỉ bảng điều khiển” trong “Chi tiết trạng thái”.

## Bước tiếp theo

- Trang, cài đặt và điều kiện để hiển thị phụ đề: [Bảng điều khiển](../reference/web-console.md)
- Tạo gói phụ đề có tên, tác giả và nhiều ngôn ngữ: [Gói phụ đề và định dạng phụ đề](../../maintenance/subtitles.md) (tiếng Trung giản thể)
