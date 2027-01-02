# Câu hỏi thường gặp

### Buổi diễn đã bắt đầu nhưng không có phụ đề

Trước hết xem trạng thái ở đầu bảng điều khiển:

- Là “Buổi diễn đang diễn ra”: phụ đề đã đang tính giờ. Kiểm tra “Vị trí hiển thị” và “Thành phần SteamVR” trong [Điều kiện để hiển thị phụ đề](web-console.md#điều-kiện-để-hiển-thị-phụ-đề). Cũng có thể mở trong trình duyệt trang có địa chỉ bảng điều khiển thêm `/subtitles` ở cuối, nếu ở đó có phụ đề thì tệp phụ đề không có vấn đề.
- Là “Đang chờ bạn vào world Live”: xem [Đã ở trong world Live nhưng vẫn hiện “Đang chờ bạn vào world Live”](#đã-ở-trong-world-live-nhưng-vẫn-hiện-đang-chờ-bạn-vào-world-live).
- Là “Không đọc được cache Live”: xem [Cache Live hiện “Không tìm thấy”](#cache-live-hiện-không-tìm-thấy).
- Là “Đang chờ buổi diễn bắt đầu”, không có đếm ngược: xem [Buổi diễn đã bắt đầu nhưng vẫn hiện “Đang chờ buổi diễn bắt đầu”](#buổi-diễn-đã-bắt-đầu-nhưng-vẫn-hiện-đang-chờ-buổi-diễn-bắt-đầu).
- Là trạng thái khác: xử lý theo hướng dẫn trong [Trạng thái](web-console.md#trạng-thái).

Nếu vẫn không có phụ đề, hãy kiểm tra [Điều kiện để hiển thị phụ đề](web-console.md#điều-kiện-để-hiển-thị-phụ-đề) từ trên xuống dưới một lượt.

### Đã ở trong world Live nhưng vẫn hiện “Đang chờ bạn vào world Live”

Mở “Chi tiết trạng thái”:

1. “VRChat” là “Không chạy”: VRChat không chạy trên máy tính này.
2. “Cache Live” là “Không tìm thấy” hoặc “Phiên bản không nhận dạng được”: xem [Cache Live hiện “Không tìm thấy”](#cache-live-hiện-không-tìm-thấy).
3. Cả hai đều bình thường: chờ world tải xong. Nếu vẫn không thay đổi, hãy vào lại world.

### Buổi diễn đã bắt đầu nhưng vẫn hiện “Đang chờ buổi diễn bắt đầu”

Phần lớn là do trong thư mục nhật ký của VRChat có nhật ký mang ngày trong tương lai. Công cụ đọc bản nhật ký mới nhất theo thời gian trong tên tệp, nên cứ đọc mãi bản đó và không thấy bản ghi của buổi diễn lần này. Nếu từng chạy VRChat sau khi chỉnh giờ máy tính sang tương lai thì sẽ để lại nhật ký như vậy.

1. Mở `%USERPROFILE%\AppData\LocalLow\VRChat\VRChat`.
2. Xóa các tệp `output_log_*.txt` có thời gian trong tên tệp muộn hơn hiện tại.

Sau khi xóa không cần khởi động lại bảng điều khiển, trạng thái sẽ tự cập nhật.

### Cache Live hiện “Không tìm thấy”

Kiểm tra lần lượt:

1. Chưa từng vào world Live Kanshasai. Vào một lần, VRChat sẽ tải về.
2. Cache của VRChat không ở vị trí mặc định. Nhập [Vị trí cache VRChat](files.md#vị-trí-của-cache-live) trong “Cài đặt nâng cao”.
3. Có nhiều bản cache của world Live, công cụ không biết dùng bản nào. Nhập đường dẫn đầy đủ của tệp `__data` muốn dùng vào “Vị trí cache VRChat”.
4. World Live đã được cập nhật. Cần phiên bản hỗ trợ world mới, xem tại [GitHub Releases](https://github.com/Tsukuyomi-Giken/kanshasai-subtitle-renderer/releases).

Khi hiện “Phiên bản không nhận dạng được”, hãy xóa cache của world này trong VRChat, rồi vào lại world để tải lại.

### Phụ đề không khớp với buổi diễn

Thời gian của tệp phụ đề phải phù hợp với “Thời gian của phụ đề” trong [Điều kiện để hiển thị phụ đề](web-console.md#điều-kiện-để-hiển-thị-phụ-đề). Phụ đề tính giờ theo cách khác có thể [ghi rõ thời gian](../../maintenance/subtitles.md#对准时间) (tiếng Trung giản thể).

### Phụ đề có ô vuông

Phông mặc định của máy tính không có những chữ này. Xem [Phông chữ](web-console.md#phông-chữ).

### Phụ đề hiện “Không dùng được tệp này”

Nguyên nhân được ghi trong cửa sổ lệnh. Thường gặp là mã hóa không đúng, định dạng không đầy đủ, hoặc thư mục có nhiều tệp phụ đề. Yêu cầu xem [Định dạng tệp phụ đề](web-console.md#định-dạng-tệp-phụ-đề) và [Đặt ở đâu](web-console.md#đặt-ở-đâu).

### Không có biểu tượng trong SteamVR

Khi công cụ này do chương trình khác khởi động thì không có biểu tượng, giao diện nằm trong chương trình đó. Trong các trường hợp khác, có thể dùng bảng điều khiển trong trình duyệt trước, sau đó kiểm tra lần lượt:

1. SteamVR đang chạy, cửa sổ lệnh cũng chưa bị đóng. Khi SteamVR vừa khởi động, hãy chờ vài giây.
2. Thư mục `steamvr-overlay` cạnh `kanshasai-subtitle-renderer.exe` đầy đủ. Nếu không đầy đủ, hãy giải nén lại gói phát hành; khi chạy từ mã nguồn thì cần [tự dựng](../../maintenance/steamvr-overlay.md#构建) (tiếng Trung giản thể).
3. Máy tính có cài [WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/). Nếu chưa có, tải từ trang web của Microsoft, chọn trình cài đặt Evergreen.
4. Không đặt [biến môi trường](web-console.md#biến-môi-trường) tắt thành phần.
5. Không chạy bảng điều khiển với quyền quản trị viên. Đóng cửa sổ lệnh, rồi bấm đúp trực tiếp vào `kanshasai-subtitle-renderer.exe` để chạy lại.

### Có cần chạy với quyền quản trị viên không

Không cần, và cũng đừng làm vậy: khi chạy với quyền quản trị viên, cả trong kính VR lẫn trên cửa sổ VRChat đều không có phụ đề.

Khi báo “không đủ quyền”, hãy chuyển thư mục công cụ đến vị trí thông thường, ví dụ “Tải xuống”.

### Có sửa đổi VRChat không

Không. Công cụ chỉ đọc nhật ký và cache của VRChat, xem [Các tệp công cụ chỉ đọc](files.md#các-tệp-công-cụ-chỉ-đọc). Phụ đề trên cửa sổ VRChat là một cửa sổ khác phủ lên trên, không chèn vào VRChat, cũng không đọc bộ nhớ của nó.
