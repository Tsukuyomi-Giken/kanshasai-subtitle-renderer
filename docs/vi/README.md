# Kanshasai Subtitle Renderer

[简体中文](../../README.md) | [繁體中文](../zh-TW/README.md) | [日本語](../ja/README.md) | [English](../en/README.md) | [한국어](../ko/README.md) | **Tiếng Việt**

Các trang tiếng Việt này được dịch bằng máy.

Khi xem Live Tsukuyomi Kanshasai trong VRChat, công cụ hiển thị phụ đề do chính bạn chuẩn bị và tự động căn khớp với thời gian buổi diễn.

- Khi chơi qua SteamVR, phụ đề hiển thị trong kính VR.
- Khi không chơi qua SteamVR, phụ đề hiển thị trên cửa sổ VRChat.
- Cũng có thể hiển thị trong trình duyệt hoặc OBS, nền có thể trong suốt.

Công cụ chỉ đọc nhật ký của VRChat và cache của world Live, không sửa đổi tệp của VRChat.

Công cụ không kèm phụ đề, bạn phải tự chuẩn bị.

Các chương trình khác cũng có thể khởi động công cụ này và hiển thị mục “Phụ đề” trong trang của chính chúng, xem [Được chương trình khác tải](../maintenance/plugin.md) (tiếng Trung giản thể).

## Cần những gì

- Windows 64 bit và ứng dụng VRChat cho Windows.
- Tệp phụ đề của riêng bạn: `.ass`, `.ssa`, `.srt` hoặc `.vtt`, yêu cầu xem [Định dạng tệp phụ đề](reference/web-console.md#định-dạng-tệp-phụ-đề).
- Để hiển thị trong kính VR hoặc trên cửa sổ VRChat, cần [WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/). Windows 11 có sẵn, Windows 10 thường cũng đã cài.
- Để hiển thị trong kính VR, còn cần chạy VRChat qua SteamVR.

## Bắt đầu nhanh

1. Tải `kanshasai-subtitle-renderer@<phiên bản>-windows-x64.7z` từ [GitHub Releases](https://github.com/Tsukuyomi-Giken/kanshasai-subtitle-renderer/releases), dùng 7-Zip giải nén vào một thư mục thông thường, ví dụ “Tải xuống”.
2. Chạy `kanshasai-subtitle-renderer.exe`. Trình duyệt sẽ mở bảng điều khiển, đừng đóng cửa sổ lệnh trước khi buổi diễn kết thúc.
3. Ở mục “Phụ đề”, bấm “Chọn tệp…” để nhập tệp phụ đề.
4. Trong VRChat, vào world Live Kanshasai. Khi buổi diễn bắt đầu, phụ đề tự động xuất hiện.

Mỗi bước sẽ thấy gì, xem [Bắt đầu nhanh](guide/getting-started.md).

## Tài liệu

Mục lục đầy đủ xem [Mục lục tài liệu](../README.md) (tiếng Trung giản thể). Các trang thường dùng:

- [Bắt đầu nhanh](guide/getting-started.md)
- [Bảng điều khiển](reference/web-console.md): trang, cài đặt, điều kiện để hiển thị phụ đề và API
- [Câu hỏi thường gặp](reference/faq.md)
- [Gói phụ đề và định dạng phụ đề](../maintenance/subtitles.md) (tiếng Trung giản thể): tạo gói phụ đề
- [Phát triển và kiểm thử](../maintenance/development.md) (tiếng Trung giản thể)

## Chạy từ mã nguồn

Cần Python 3.9 trở lên và [uv](https://docs.astral.sh/uv/). Chạy ở thư mục gốc của kho mã:

```powershell
uv sync
uv run python packaging/build_renderer.py
uv run python -m kanshasai_subtitle_renderer
```

Phụ đề đã nhập nằm trong thư mục `subtitles` ở thư mục gốc của kho mã. Để hiển thị phụ đề trong kính VR hoặc trên cửa sổ VRChat, còn phải [dựng thành phần SteamVR](../maintenance/steamvr-overlay.md#构建) (tiếng Trung giản thể).

## Thư mục

| Đường dẫn | Nội dung |
| --- | --- |
| [`kanshasai_subtitle_renderer/`](../../kanshasai_subtitle_renderer/) | Bảng điều khiển: chương trình Python, các trang và bản dịch |
| [`steamvr-overlay/`](../../steamvr-overlay/) | Thành phần SteamVR: chương trình Windows (C++) hiển thị phụ đề trong kính VR và trên cửa sổ VRChat |
| [`packaging/`](../../packaging/) | Các script dựng và đóng gói, hướng dẫn kèm theo gói phát hành, phông chữ tiêu đề đầy đủ |
| [`scripts/`](../../scripts/) | Các script cập nhật số phiên bản và nhật ký thay đổi |
| [`.changeset/`](../../.changeset/README.md) (tiếng Trung giản thể) | Các ghi chú chờ phát hành |
| [`tests/`](../../tests/) | Kiểm thử |
| [`docs/`](../README.md) (tiếng Trung giản thể) | Tài liệu |

## Giấy phép

Copyright (C) 2027 月读技研 (Tsukuyomi-Giken) × 上海辉夜幻乐团 (Team Shanghai Kaguya)

“Kanshasai Subtitle Renderer” là phần mềm mã nguồn mở, phát hành theo [Giấy phép Công cộng Mozilla phiên bản 2.0](../../LICENSE) (MPL-2.0), không kèm bất kỳ bảo đảm nào.

Các thành phần khác được phân phối cùng công cụ có giấy phép riêng:

| Thành phần | Giấy phép |
| --- | --- |
| Trình kết xuất phụ đề (JASSUB) | [`packaging/subtitle-renderer/LICENSES.txt`](../../packaging/subtitle-renderer/LICENSES.txt) |
| OpenVR và WebView2 mà thành phần SteamVR dùng | `steamvr-overlay/LICENSES.txt` trong gói phát hành, xem [Thành phần SteamVR](../maintenance/steamvr-overlay.md) (tiếng Trung giản thể) |
| Phông chữ tiêu đề Kaguya Pop Sans | [`OFL.txt`](../../kanshasai_subtitle_renderer/static/fonts/OFL.txt) |
