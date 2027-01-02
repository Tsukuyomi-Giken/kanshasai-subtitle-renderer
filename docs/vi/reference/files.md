# Tệp và thư mục

Thư mục chạy là thư mục chứa `kanshasai-subtitle-renderer.exe`; khi chạy từ mã nguồn thì là thư mục gốc của kho mã.

## Các tệp trong gói phát hành

| Đường dẫn | Nội dung |
| --- | --- |
| `kanshasai-subtitle-renderer.exe`, `_internal/` | Chương trình bảng điều khiển, hai thứ này phải đặt cùng nhau |
| `subtitles/` | Thư mục trống, để đặt [phụ đề của riêng bạn](web-console.md#phụ-đề) |
| `subtitle-renderer/` | Thành phần vẽ phụ đề và giấy phép của nó. Nếu thiếu hoặc bị sửa đổi thì không hiển thị phụ đề |
| `steamvr-overlay/` | Thành phần SteamVR: bảng SteamVR, cùng phụ đề trong kính VR và trên cửa sổ VRChat. Có thể xóa, sau khi xóa chỉ hiển thị được phụ đề trong OBS hoặc trình duyệt |
| `plugin.json`, `panel/` | Dành cho [các chương trình khác tải công cụ này](../../maintenance/plugin.md) (tiếng Trung giản thể). Không cần đến khi bạn tự chạy công cụ |
| `README.txt` | Hướng dẫn sử dụng ngắn gọn |
| `LICENSE.txt` | Giấy phép của phần mềm này: MPL-2.0 |

Trước khi xóa `steamvr-overlay/`, hãy bỏ chọn [Tự khởi động cùng SteamVR](web-console.md#tự-khởi-động-cùng-steamvr) trước.

Khi đổi sang phiên bản mới, hãy sao chép phụ đề trong `subtitles` và `kanshasai-subtitle-renderer.config.json` sang thư mục mới.

## Các tệp công cụ ghi ra

| Vị trí | Nội dung |
| --- | --- |
| `kanshasai-subtitle-renderer.config.json` trong thư mục chạy | [Cài đặt được lưu](web-console.md#cài-đặt-được-lưu) |
| `subtitles/` trong thư mục chạy | [Phụ đề đã nhập](web-console.md#nhập-phụ-đề). Trong lúc nhập, bên trong có một thư mục tạm tên bắt đầu bằng `.import-`, được xóa khi nhập xong |
| `%LocalAppData%\Kanshasai-Subtitle-Renderer\overlay-webview` | Các tệp trình duyệt sinh ra khi thành phần SteamVR hiển thị trang web |
| `kanshasai-subtitle-renderer-overlay-*` trong thư mục tạm | Trạng thái chạy của thành phần SteamVR, tự động xóa khi kết thúc |

Khi gỡ bỏ công cụ, hãy đóng bảng điều khiển trước, rồi xóa thư mục công cụ và `%LocalAppData%\Kanshasai-Subtitle-Renderer`.

## Các tệp công cụ chỉ đọc

Công cụ đọc các tệp dưới đây, không sửa đổi chúng:

| Vị trí | Công dụng |
| --- | --- |
| `output_log_*.txt` mới nhất trong `%USERPROFILE%\AppData\LocalLow\VRChat\VRChat` | Biết bạn có đang ở trong world Live hay không, và buổi diễn đã diễn ra đến đâu |
| `config.json` trong cùng thư mục | Tìm vị trí cache của VRChat |
| Cache của world Live Kanshasai | Biết giờ bắt đầu |

Nhật ký mới nhất được xác định theo thời gian trong tên tệp. Khi thư mục có nhật ký mang ngày trong tương lai, công cụ không đọc được bản ghi của buổi diễn lần này, xem [Buổi diễn đã bắt đầu nhưng vẫn hiện “Đang chờ buổi diễn bắt đầu”](faq.md#buổi-diễn-đã-bắt-đầu-nhưng-vẫn-hiện-đang-chờ-buổi-diễn-bắt-đầu).

Tên và mã số người chơi trong nhật ký không được lưu lại.

### Vị trí của cache Live

Cache là một tệp `__data` trong thư mục `Cache-WindowsPlayer`. Chỉ có sau khi bạn vào world Live Kanshasai một lần trong VRChat. Vị trí mặc định là:

```text
%USERPROFILE%\AppData\LocalLow\VRChat\VRChat\Cache-WindowsPlayer\<thư mục>\<thư mục>\__data
```

Khi `config.json` của VRChat đã đổi vị trí cache bằng `cache_directory`, công cụ tự động dùng vị trí đã đổi.

Khi không tự động phát hiện được, hãy nhập đường dẫn đầy đủ vào “Vị trí cache VRChat” trong bảng điều khiển, có thể là một trong các loại sau:

- thư mục `Cache-WindowsPlayer`, hoặc thư mục trực tiếp chứa nó;
- tệp `__data` của world Live, hoặc thư mục chứa nó;
- `config.json` của VRChat, hoặc thư mục chứa nó.

## Liên quan

- [Bảng điều khiển](web-console.md)
- [Câu hỏi thường gặp](faq.md)
