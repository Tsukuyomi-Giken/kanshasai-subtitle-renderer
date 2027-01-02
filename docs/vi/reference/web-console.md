# Bảng điều khiển

Bảng điều khiển là một trang web chạy trên máy của bạn, địa chỉ mặc định là `http://127.0.0.1:17842/`. Dùng nó để chọn phụ đề, xem trạng thái buổi diễn và thay đổi cài đặt. Phụ đề do cùng chương trình này cung cấp, nên trong lúc hiển thị phụ đề chương trình phải luôn chạy.

## Khởi động và dừng

- **Khởi động**: Chạy `kanshasai-subtitle-renderer.exe`. Khi chạy từ mã nguồn, chạy `uv run python -m kanshasai_subtitle_renderer` ở thư mục gốc của kho mã. Bảng điều khiển sẽ mở bằng trình duyệt mặc định, nếu không tự mở thì hãy tự truy cập địa chỉ ở trên.
- **Dừng**: Đóng cửa sổ lệnh, hoặc nhấn `Ctrl+C` trong cửa sổ đó. Đóng trang trong trình duyệt không ảnh hưởng đến phụ đề.
- **Khởi động thêm lần nữa**: Khi bảng điều khiển đang chạy, công cụ chỉ mở lại trang, không khởi động bảng điều khiển thứ hai. Cửa sổ lệnh của lần này đóng khi nhấn Enter.
- **Cổng đang bị dùng**: Công cụ tự động chuyển sang cổng kế tiếp, cửa sổ lệnh ghi “端口 … 被占用，改用 …。” (cổng … đang bị dùng, chuyển sang …). Địa chỉ thực tế có trong cửa sổ lệnh và trong [Chi tiết trạng thái](#chi-tiết-trạng-thái).

Cửa sổ lệnh hiển thị địa chỉ, cách dừng, các yêu cầu bị lỗi và lý do tệp phụ đề không dùng được.

### Biến môi trường

Tất cả đều không bắt buộc:

| Tên | Mặc định | Mô tả |
| --- | --- | --- |
| `KANSHASAI_SUBTITLE_RENDERER_PORT` | `17842` | Bắt đầu thử từ cổng nào |
| `KANSHASAI_SUBTITLE_RENDERER_HOST` | `127.0.0.1` | Địa chỉ lắng nghe. Khi đặt thành một địa chỉ cụ thể, tự động cho phép truy cập bằng địa chỉ đó |
| `KANSHASAI_SUBTITLE_RENDERER_ALLOWED_HOSTS` | Chưa đặt | Cho phép truy cập thêm bằng những tên máy chủ nào, phân cách bằng dấu phẩy hoặc dấu cách. Cần điền khi lắng nghe `0.0.0.0` |
| `KANSHASAI_SUBTITLE_RENDERER_NO_BROWSER` | Chưa đặt | Khi đặt thành `1`, không mở trình duyệt và cũng không khởi động thành phần SteamVR |
| `KANSHASAI_SUBTITLE_RENDERER_NO_OVERLAY` | Chưa đặt | Khi đặt thành `1`, không khởi động thành phần SteamVR: không có bảng SteamVR, không có phụ đề trong kính VR và trên cửa sổ VRChat |

Bảng điều khiển không có mật khẩu. Đừng để nó lắng nghe trên mạng không đáng tin cậy.

### Tùy chọn khởi động

Dành cho các chương trình khác khởi động công cụ này, bình thường không cần:

| Tùy chọn | Mô tả |
| --- | --- |
| `--no-browser` | Không mở trang trong trình duyệt, thành phần SteamVR vẫn khởi động như thường |
| `--parent-pid <mã tiến trình>` | Khi tiến trình này kết thúc, công cụ cũng kết thúc. Nếu đã có bảng điều khiển đang chạy, hoặc tiến trình này không còn nữa, công cụ thoát ngay, không chờ nhấn phím. Thanh dưới cùng của SteamVR không có biểu tượng và [bảng](#bảng-steamvr) của công cụ này, phụ đề trong kính VR vẫn hiển thị như thường |
| `--status-file <đường dẫn>` | Khi bảng điều khiển đã truy cập được, ghi địa chỉ vào tệp này, ví dụ `{"url": "http://127.0.0.1:17842/", "pid": 1234}`. Nếu đã có bảng điều khiển đang chạy, địa chỉ được ghi là của bảng điều khiển đó, `pid` là `null` |

Để xác nhận một địa chỉ là bảng điều khiển của công cụ này, hãy gửi yêu cầu tới `/api/health`, xem [API](#api). Tệp `plugin.json` trong gói phát hành có ghi lệnh khởi động này, cách dùng xem [Được chương trình khác tải](../../maintenance/plugin.md) (tiếng Trung giản thể).

## Dùng trong VR

### Bảng SteamVR

Khi SteamVR đang chạy, thanh dưới cùng sẽ có biểu tượng Kanshasai Subtitle Renderer, bấm vào là mở bảng điều khiển. Đây là cùng một bảng điều khiển với bản trong trình duyệt, có thể mở cả hai cùng lúc.

1. Khởi động SteamVR và `kanshasai-subtitle-renderer.exe`, cái nào trước cũng được. Nếu mở bảng điều khiển trước, biểu tượng xuất hiện trong vài giây sau khi SteamVR khởi động.
2. Đeo kính VR, mở menu SteamVR, bấm biểu tượng Kanshasai Subtitle Renderer trên thanh dưới cùng.
3. Dùng tia laser của tay cầm để bấm và cuộn. Bấm vào ô nhập sẽ hiện bàn phím của SteamVR.

- Khi đổi phụ đề, ngôn ngữ, giao diện hoặc chủ đề ở một bên, bên kia tự động cập nhật theo. “Tự khởi động Kanshasai Subtitle Renderer cùng SteamVR” thì phải tải lại trang mới cập nhật.
- Trong bảng SteamVR không có nút “Chọn tệp…”, “Chọn thư mục…” và “Mở thư mục phụ đề”, cũng không kéo tệp vào được; khi nhập hãy nhập trực tiếp vị trí.
- Đóng menu SteamVR hoặc chuyển sang bảng khác không ảnh hưởng đến phụ đề.
- Sau khi thoát SteamVR, biểu tượng biến mất, bảng điều khiển vẫn tiếp tục chạy; khởi động lại SteamVR thì biểu tượng xuất hiện lại.
- Khi truyền phát bằng Steam Frame, biểu tượng có thể hiện thành “?”, bấm vào vẫn dùng được bình thường.
- Khi khởi động kèm `--parent-pid` thì không có biểu tượng và bảng, giao diện nằm trong chương trình đã khởi động công cụ này.

Bảng này do thành phần SteamVR trong [thư mục `steamvr-overlay`](files.md#các-tệp-trong-gói-phát-hành) hiển thị, cần WebView2 Runtime của Windows. Nếu không có biểu tượng, xem [Không có biểu tượng trong SteamVR](faq.md#không-có-biểu-tượng-trong-steamvr).

### Tự khởi động cùng SteamVR

Sau khi đánh dấu chọn trong “Cài đặt nâng cao”, mỗi lần khởi động SteamVR đều sẽ khởi động bảng điều khiển và mở trang trên màn hình máy tính. Cửa sổ lệnh có thể bị thu nhỏ, đừng đóng nó trong lúc sử dụng.

- Cài đặt này do SteamVR lưu. Khi SteamVR không chạy thì không xem và không sửa được: hãy khởi động SteamVR trước rồi mở lại “Cài đặt nâng cao”.
- Trước khi di chuyển hoặc xóa thư mục công cụ, hãy bỏ chọn trước. Sau khi di chuyển, chọn lại ở vị trí mới; nếu quên bỏ chọn trước khi di chuyển, ở vị trí mới hãy bỏ chọn rồi chọn lại.
- Khi không có thành phần SteamVR, chạy từ mã nguồn, chạy bảng điều khiển với quyền quản trị viên, hoặc khởi động kèm `--parent-pid`, sẽ không có tùy chọn này.

### Các cách truyền phát khác nhau

| Cách truyền phát | Phụ đề hiển thị ở đâu | Điều khiển bảng điều khiển bằng cách nào |
| --- | --- | --- |
| Steam Link, Virtual Desktop, Pico Connect và tương tự, chạy VRChat qua SteamVR | Trong tầm nhìn của kính VR | Bảng SteamVR |
| Virtual Desktop (VDXR), Quest Link, Air Link và tương tự, không đi qua SteamVR | Chỉ trên cửa sổ VRChat của máy tính, trong kính VR không thấy | Hình ảnh màn hình máy tính trong kính VR |

## Nội dung trang

### Trạng thái

Một dòng chữ ở đầu trang, cho biết hiện có hiển thị được phụ đề hay không:

| Trạng thái | Ý nghĩa |
| --- | --- |
| Đang kiểm tra… | Trang vừa mở, chưa có kết quả |
| Không kiểm tra được trạng thái | Không kết nối được với bảng điều khiển. Hãy kiểm tra cửa sổ lệnh còn mở, rồi làm mới trạng thái |
| Thiếu thành phần phụ đề | Thư mục `subtitle-renderer` bị thiếu, không đầy đủ hoặc đã bị sửa đổi. Giải nén lại theo hướng dẫn trên trang |
| Chưa có tệp phụ đề | Trong thư mục `subtitles` không có phụ đề |
| Không có phụ đề để hiển thị | Có phụ đề nhưng đều không dùng được. Nguyên nhân được ghi trong cửa sổ lệnh |
| Không hiển thị phụ đề | Đã chọn “Không hiển thị phụ đề” |
| Đang chờ bạn vào world Live | Chưa biết tiến độ buổi diễn, thường là do chưa vào world Live |
| Không đọc được cache Live | Đã ở trong world Live nhưng không tìm thấy hoặc không đọc được cache của nó. Xem [Cache Live hiện “Không tìm thấy”](faq.md#cache-live-hiện-không-tìm-thấy) |
| Đang chờ buổi diễn bắt đầu | Đã ở trong world Live, chưa biết khi nào buổi diễn bắt đầu. Nếu buổi diễn đã bắt đầu, xem [Buổi diễn đã bắt đầu nhưng vẫn hiện “Đang chờ buổi diễn bắt đầu”](faq.md#buổi-diễn-đã-bắt-đầu-nhưng-vẫn-hiện-đang-chờ-buổi-diễn-bắt-đầu) |
| Buổi diễn bắt đầu sau … | Đã biết giờ bắt đầu, đang đếm ngược |
| Buổi diễn đang diễn ra | Đang hiển thị phụ đề |
| Buổi diễn đã kết thúc | Buổi diễn đã kết thúc |

Tiến độ buổi diễn cập nhật mỗi giây, các trạng thái khác được kiểm tra mỗi 10 giây, khi trang bị ẩn thì không kiểm tra.

Khi có lỗi hoặc cảnh báo, bên dưới trạng thái ghi nguyên nhân và cách xử lý, bên cạnh hiện nút “Làm mới trạng thái”. Khi vấn đề được giải quyết, chúng tự biến mất.

### Phụ đề

Bên dưới “Đã phát hiện các phụ đề sau”, mỗi bản phụ đề trong thư mục `subtitles` chiếm một dòng, bấm vào là chuyển sang bản đó. Mỗi dòng ghi tên tệp phụ đề kèm phần mở rộng, ví dụ `Festival-CN.ass`. Với phụ đề có tên khác tên tệp (nằm trong thư mục, hoặc gói phụ đề có ghi tên), tên được ghi trước, tên tệp nằm ở dòng chữ nhỏ bên dưới.

Nếu phụ đề ghi rõ nhiều ngôn ngữ, có thể chỉ hiển thị một ngôn ngữ. Khi không muốn xem phụ đề, chọn “Không hiển thị phụ đề”. Lựa chọn được lưu lại và dùng chung cho mọi trang.

Khi chưa chọn lần nào, hoặc bản đã chọn không dùng được, công cụ hiển thị bản dùng được đầu tiên theo thứ tự tên. Liệt kê tối đa 64 bản, nếu vượt quá thì trang sẽ nhắc chuyển bớt những bản không cần.

#### Nhập phụ đề

Có bốn cách dùng “Nhập phụ đề”:

- Bấm “Chọn tệp…” rồi chọn một hoặc nhiều tệp, có thể là phụ đề, phông chữ và tệp nén `.zip`.
- Bấm “Chọn thư mục…” rồi chọn một thư mục.
- Kéo tệp hoặc thư mục vào khu vực “Nhập phụ đề”, có thể kéo nhiều mục cùng lúc.
- Trong ô nhập, nhập vị trí đầy đủ của tệp, thư mục hoặc tệp nén, rồi nhấn Enter hoặc rời khỏi ô nhập.

Bảng điều khiển sao chép các tệp cần thiết vào `subtitles` rồi chọn phụ đề vừa nhập; khi nhập nhiều bản, bản cuối cùng được chọn. Tệp gốc không thay đổi.

| Nội dung được nhập | Nội dung sao chép vào `subtitles` |
| --- | --- |
| Một hoặc nhiều tệp phụ đề | Từng tệp phụ đề |
| Tệp phụ đề, chọn cùng với phông chữ | Mỗi tệp phụ đề một thư mục, mang tên tệp phụ đề bỏ phần mở rộng, bên trong là tệp phụ đề và toàn bộ phông chữ |
| Thư mục có `subtitles.json` | Một thư mục cùng tên, bên trong là `subtitles.json` cùng các tệp phụ đề và phông chữ mà nó ghi rõ |
| Thư mục không có `subtitles.json`, chỉ có một tệp phụ đề | Một thư mục cùng tên, bên trong là tệp phụ đề và toàn bộ tệp phông chữ |
| Thư mục không có `subtitles.json`, có nhiều tệp phụ đề | Giống như chọn trực tiếp phụ đề và phông chữ bên trong |
| Tệp nén `.zip` | Giống như thư mục. Khi các tệp nằm ngay trong tệp nén, thư mục lấy tên của tệp nén; khi toàn bộ nội dung nằm trong một thư mục, dùng thư mục đó |

- Nếu trong `subtitles` đã có tệp hoặc thư mục cùng tên, toàn bộ được thay bằng bản mới. Muốn cập nhật phụ đề, chỉ cần nhập lại một lần nữa.
- Khi nhập nhiều tệp phụ đề cùng với phông chữ, nếu có hơn 32 phông chữ, có phông chữ lớn hơn 64 MB, hoặc có các tệp phụ đề chỉ khác phần mở rộng (ví dụ `live.ass` và `live.srt`), chỉ nhập tệp phụ đề, không kèm phông chữ.
- Không sao chép thư mục con và các tệp khác. Tệp hoặc thư mục được chọn không được là liên kết hay lối tắt.
- Tệp nén chỉ hỗ trợ `.zip` và không được có mật khẩu. Bên trong có tối đa 1000 tệp dùng được, tổng cộng 512 MB.
- Mỗi lần kéo vào tối đa 1000 tệp, tổng cộng 512 MB, chỉ tính phụ đề, phông chữ, `.zip` và `subtitles.json`. Khi không có tệp nào nhập được, hoặc vượt quá giới hạn, sẽ hiện “Không nhập được phụ đề”.
- Phụ đề không dùng được sẽ không được nhập, nguyên nhân được ghi trong cửa sổ lệnh. Khi nhập nhiều bản cùng lúc, chỉ nhập những bản dùng được.
- Nếu sau khi nhập, `subtitles` sẽ có hơn 64 bản thì không bản nào được nhập.
- Nếu phụ đề được nhập vị trí hoặc được chọn đã nằm trong `subtitles`, công cụ không sao chép mà chỉ chọn nó.

“Yêu cầu về tệp phụ đề” bên trên “Nhập phụ đề” mặc định được thu gọn, liệt kê ngắn gọn các yêu cầu về định dạng, thời gian và phông chữ của phụ đề. Phần giải thích đầy đủ nằm ở các mục bên dưới.

#### Đặt ở đâu

Cũng có thể tự đặt tệp vào thư mục `subtitles`. Bấm “Mở thư mục phụ đề” để mở thư mục này trong File Explorer. Sau khi thêm, thay hoặc chuyển đi không cần khởi động lại bảng điều khiển, danh sách trên trang được cập nhật trong vòng 10 giây:

- tệp phụ đề đặt trực tiếp trong `subtitles`;
- hoặc một thư mục trong `subtitles`, bên trong có một tệp phụ đề và phông chữ của nó.

Khi thư mục có nhiều tệp phụ đề, hoặc muốn ghi rõ tên, tác giả và ngôn ngữ, hãy thêm một tệp mô tả, xem [Gói phụ đề và định dạng phụ đề](../../maintenance/subtitles.md) (tiếng Trung giản thể). Tệp và thư mục không được là liên kết hay lối tắt.

#### Định dạng tệp phụ đề

Hỗ trợ `.ass`, `.ssa`, `.srt` và `.vtt`. Mã hóa là UTF-8, hoặc UTF-16 có BOM. Mỗi tệp tối đa 64 MB.

| Định dạng | Cách hiển thị | Yêu cầu về nội dung |
| --- | --- | --- |
| `.ass`, `.ssa` | Hiển thị theo kiểu, vị trí và hiệu ứng trong tệp | Có `[Script Info]`, `[Events]` và kiểu (`[V4+ Styles]` hoặc `[V4 Styles]`). Ba phần này cộng lại tối đa 300.000 dòng, 1.000 kiểu |
| `.srt`, `.vtt` | Đều hiển thị thành chữ trắng căn giữa ở phía dưới khung hình, có viền tối màu | Tối đa 300.000 dòng, mỗi câu tối đa 10.000 ký tự. Dòng đầu tiên của `.vtt` là `WEBVTT` |

`.srt` và `.vtt` giữ lại xuống dòng, chữ nghiêng, chữ đậm và gạch chân, `.srt` còn giữ các thẻ vị trí như `{\an8}`. Màu sắc, phông chữ và các thẻ khác không có tác dụng. Phông của chữ xem [Phông chữ](#phông-chữ) bên dưới.

Trong `.srt` và `.vtt`, tiếng Trung và tiếng Nhật không có dấu cách sẽ không tự xuống dòng, một dòng chứa được khoảng 35 chữ, dài hơn thì phải xuống dòng trong tệp.

#### Phông chữ

Phụ đề có thể kèm phông chữ. Tệp phông chữ đặt cùng thư mục với phụ đề, có thể là `.ttf`, `.otf`, `.ttc` hoặc `.woff2`, tối đa 32 tệp, mỗi tệp tối đa 64 MB. Tệp phụ đề đặt trực tiếp trong `subtitles` không dùng các tệp phông chữ nằm cạnh nó.

- `.ass` và `.ssa`: dùng phông chữ nhúng trong tệp phụ đề và phông chữ trong thư mục, tên phải khớp với `Fontname` của kiểu phụ đề.
- `.srt` và `.vtt`: toàn bộ chữ dùng phông chữ đầu tiên trong thư mục, xếp theo tên tệp; khi có `subtitles.json` thì là phông đầu tiên trong `fonts`. Phông chữ này không được là `.woff2`, nếu không sẽ không có tác dụng.

Phông chữ không kèm theo, hoặc những chữ không có trong phông chữ kèm theo, được hiển thị bằng phông mặc định của máy tính. Windows tiếng Trung, tiếng Nhật và tiếng Hàn dùng phông chữ của giao diện, ví dụ tiếng Trung giản thể là Microsoft YaHei, tiếng Nhật là Yu Gothic UI; Windows ngôn ngữ khác dùng Microsoft YaHei, phông này có chữ tiếng Trung và tiếng Nhật.

Những chữ mà phông mặc định cũng không có sẽ hiển thị thành ô vuông, ví dụ một số chữ giản thể trên Windows tiếng Nhật. Khi đó cần dùng phông chữ có những chữ này.

#### Điều kiện để hiển thị phụ đề

Kiểm tra từ trên xuống dưới, mọi điều kiện đều phải được đáp ứng:

1. **Phụ đề**: Trong “Đã phát hiện các phụ đề sau” đã chọn một bản phụ đề dùng được. Khi hiện “Không dùng được tệp này”, nguyên nhân được ghi trong cửa sổ lệnh.
2. **Thời gian của phụ đề**: Buổi diễn bắt đầu từ giây 0, hoặc khớp với bản ghi phát sóng chính thức (buổi diễn bắt đầu từ 29 phút 52 giây). Phụ đề tính giờ theo cách khác, hoặc chỉ có một phần buổi diễn, cần [ghi rõ thời gian](../../maintenance/subtitles.md#对准时间) (tiếng Trung giản thể) trong tệp mô tả.
3. **Trình kết xuất phụ đề**: Thư mục `subtitle-renderer` đầy đủ, chưa bị sửa đổi.
4. **Luôn chạy**: Cửa sổ lệnh luôn mở. Khi hiển thị trong OBS hoặc trình duyệt, trang phụ đề cũng phải luôn mở.
5. **Cache Live**: Trong [Chi tiết trạng thái](#chi-tiết-trạng-thái) là “Đã tìm thấy”.
6. **VRChat**: Đang chạy, bạn đang ở trong world Live Kanshasai và buổi diễn đang diễn ra.
7. **Vị trí hiển thị**: Đáp ứng một trong các mục sau thì phụ đề hiển thị ở đó.
   - Trong tầm nhìn của kính VR: SteamVR đang chạy và bạn chơi VRChat qua SteamVR.
   - Trên cửa sổ VRChat: SteamVR không chạy, VRChat dùng chế độ cửa sổ hoặc toàn màn hình không viền, không bị thu nhỏ, và không bị cửa sổ chạy với quyền quản trị viên che (che một phần cũng không được).
   - Trong OBS hoặc trình duyệt: đã mở [trang phụ đề](#hiển-thị-trong-obs-hoặc-trình-duyệt).
8. **Thành phần SteamVR**: Phụ đề trong kính VR và trên cửa sổ VRChat cần nó, OBS và trình duyệt thì không. Thư mục `steamvr-overlay` đầy đủ, Windows có cài WebView2 Runtime, bảng điều khiển không chạy với quyền quản trị viên, và không dùng [biến môi trường](#biến-môi-trường) để tắt thành phần.

Khi nhật ký không ghi bạn đang ở world nào, ví dụ VRChat đã tắt nhật ký, công cụ chỉ hiển thị phụ đề theo giờ bắt đầu trong cache, bắt đầu từ khi VRChat khởi động đủ 60 giây, bất kể bạn có ở trong world Live hay không.

#### Trường hợp không hỗ trợ

Khi trên cùng một máy tính có một chương trình khác cũng đang hiển thị phụ đề cho buổi diễn này, phụ đề sẽ xuất hiện hai lần. Chỉ chọn phụ đề ở một trong hai chương trình.

#### Hiển thị trong OBS hoặc trình duyệt

Mở `http://127.0.0.1:<cổng>/subtitles`, nền màu tối, khi không có phụ đề sẽ có một câu giải thích lý do. Thêm `?transparent=1` thì nền trong suốt, không hiện lời giải thích, phù hợp với nguồn trình duyệt của OBS.

Trang nền tối tải phụ đề ngay từ trước khi buổi diễn bắt đầu, có thể dùng để kiểm tra tệp phụ đề có tải được hay không.

### Cài đặt nâng cao

Mặc định được thu gọn:

- **Tự khởi động Kanshasai Subtitle Renderer cùng SteamVR**: xem [Tự khởi động cùng SteamVR](#tự-khởi-động-cùng-steamvr).
- **Vị trí cache VRChat**: Khi để trống thì tự động phát hiện, trong ô hiện vị trí đã phát hiện bằng chữ màu nhạt. Sau khi nhập, nhấn Enter hoặc rời khỏi ô nhập là công cụ kiểm tra và lưu, cũng có thể bấm “Chọn thư mục…”. Những gì có thể nhập xem [Vị trí của cache Live](files.md#vị-trí-của-cache-live). Khi vị trí đã lưu không còn dùng được, công cụ chuyển sang tự động phát hiện, và ô nhập này được chuyển lên dưới trạng thái ở đầu trang.

### Chi tiết trạng thái

Mặc định được thu gọn, mở ra khi cần tìm nguyên nhân sự cố:

- **VRChat**: “Đang chạy” hoặc “Không chạy”.
- **Cache Live**: trạng thái và đường dẫn tệp.
  - Đã tìm thấy: đã tìm thấy cache của world Live và đọc được giờ bắt đầu.
  - Phiên bản không nhận dạng được: đã tìm thấy cache của world Live nhưng không đọc được giờ bắt đầu.
  - Không tìm thấy: không tìm thấy cache dùng được, nguyên nhân xem [Cache Live hiện “Không tìm thấy”](faq.md#cache-live-hiện-không-tìm-thấy).
- **Địa chỉ bảng điều khiển**: địa chỉ và cổng thực tế.

### Ngôn ngữ và giao diện

Bấm nút menu ở góc trên bên phải để chọn:

- **Ngôn ngữ**: 简体中文, 繁體中文, 日本語, English, 한국어 và Tiếng Việt. Khi chưa chọn thì theo ngôn ngữ của trình duyệt, các ngôn ngữ khác hiển thị tiếng Anh.
- **Giao diện**: Hệ thống (mặc định), Sáng hoặc Tối.

Chữ, lỗi và cảnh báo trên trang đều dùng ngôn ngữ đã chọn. Cửa sổ lệnh, cửa sổ chọn tệp và cửa sổ chọn thư mục chỉ có tiếng Trung giản thể.

Trang cần Edge hoặc Chrome 123, Firefox 125, Safari 17.5 hoặc phiên bản mới hơn.

### Trang giới thiệu

Bấm “Về phần mềm này” ở cuối trang, trong đó có Phiên bản, Nhóm thảo luận (dùng chung), Thiết kế biểu tượng, Thiết kế chủ đề, Phông chữ tiêu đề, Suất diễn chính thức và Chủ đề trang.

**Chủ đề trang** có thể chọn “Mặc định” hoặc “CPK!”, chỉ thay đổi diện mạo của bảng điều khiển và trang giới thiệu.

#### Suất diễn chính thức

Liệt kê toàn bộ suất diễn chính thức theo múi giờ của máy tính đang mở trang, đánh dấu “Còn …”, “Đang diễn ra” hoặc “Đã kết thúc”. Mỗi suất dài khoảng 55 phút 38 giây.

## Cài đặt được lưu

Cài đặt tự động lưu vào `kanshasai-subtitle-renderer.config.json` trong thư mục chạy, dùng chung cho mọi trang:

| Tùy chọn trên trang | Trường | Giá trị mặc định |
| --- | --- | --- |
| Vị trí cache VRChat | `cache_path` | `null` (tự động phát hiện) |
| Ngôn ngữ | `language` | `null` (theo ngôn ngữ của trình duyệt); có thể chọn `zh-CN`, `zh-TW`, `ja`, `en`, `ko`, `vi` |
| Giao diện | `color_scheme` | `system`; có thể chọn `light`, `dark` |
| Chủ đề trang | `theme` | `default`; “CPK!” là `film` |
| Phụ đề đã chọn | `subtitle_pack` | `null` (bản dùng được đầu tiên); không hiển thị phụ đề là chuỗi rỗng `""` |
| Ngôn ngữ của phụ đề | `subtitle_language` | `null` (tất cả ngôn ngữ) |

- Trước khi tự sửa tệp này, hãy đóng bảng điều khiển trước. Thay đổi trong lúc bảng điều khiển đang chạy sẽ không có hiệu lực, còn có thể bị ghi đè.
- Khi không đọc được tệp, bảng điều khiển dùng cài đặt mặc định, thay đổi sẽ không được lưu. Hãy sửa hoặc xóa tệp, rồi làm mới trang.
- Muốn khôi phục cài đặt mặc định, đóng bảng điều khiển rồi xóa tệp này.

## API

Trang dùng các API cục bộ sau:

| Phương thức và đường dẫn | Công dụng |
| --- | --- |
| `GET /api/status` | Trạng thái của VRChat, cache Live và vị trí cache |
| `GET /api/config`, `POST /api/config` | Đọc hoặc sửa [cài đặt được lưu](#cài-đặt-được-lưu) |
| `POST /api/cache-location` | Đặt vị trí cache VRChat, hoặc mở cửa sổ chọn thư mục |
| `GET /api/steamvr`, `POST /api/steamvr` | Đọc hoặc sửa “Tự khởi động Kanshasai Subtitle Renderer cùng SteamVR” |
| Các đường dẫn bắt đầu bằng `/api/subtitles` | Phụ đề, phông chữ, trình kết xuất và tiến độ buổi diễn, xem [API phụ đề](../../maintenance/subtitles.md#接口) (tiếng Trung giản thể) |
| `GET /api/health` | Trả về chuỗi cố định `kanshasai-subtitle-renderer`, dùng để nhận ra bảng điều khiển đang chạy |

Nội dung yêu cầu `POST` là một đối tượng JSON. Khi thất bại, trả về HTTP 4xx hoặc 5xx cùng `{"ok": false, "error": "..."}`.

Nội dung lỗi và cảnh báo dùng [ngôn ngữ của trang](#ngôn-ngữ-và-giao-diện). Khi yêu cầu có header `X-Page-Language`, ngôn ngữ ghi trong đó được dùng thay thế, ví dụ `X-Page-Language: ja`. Mọi yêu cầu của mục “Phụ đề” đều có header này.

`GET /api/status` trả về:

| Trường | Nội dung |
| --- | --- |
| `vrchat_running` | VRChat có đang chạy hay không |
| `live_cache` | `path` là đường dẫn tệp, khi không tìm thấy là `null`; `label` là trạng thái trong [Chi tiết trạng thái](#chi-tiết-trạng-thái), luôn là tiếng Trung giản thể |
| `cache_location` | `mode` là `auto` hoặc `manual`; `path` là vị trí nhập thủ công |
| `cache_location_error` | Thông báo khi vị trí cache đã lưu không còn dùng được, bình thường là `null` |
| `detected_cache_root` | Thư mục `Cache-WindowsPlayer` được tự động phát hiện, khi không có là `null` |
| `config_revision` | Số phiên bản của cài đặt. Khi khác với `revision` của `GET /api/config` nghĩa là cài đặt đã thay đổi |
| `console_url` | Địa chỉ bảng điều khiển |

Các API khác:

- `POST /api/config`: chỉ gửi các trường cần sửa, những trường không gửi giữ nguyên. Khi giá trị không hợp lệ, trả về 400, cài đặt cũ không đổi.
- `POST /api/cache-location`: `{"path": "D:/VRChatCache"}` chỉ định vị trí, `{"path": null}` trở lại tự động phát hiện, `{"browse": true, "path": null}` mở cửa sổ chọn thư mục. Khi người dùng hủy chọn, trả về `{"ok": true, "cancelled": true}`.
- `POST /api/steamvr`: nội dung yêu cầu là `{"autolaunch": true}` hoặc `{"autolaunch": false}`. Khi đọc, `available` cho biết có đặt được hay không, `autolaunch` là `null` khi không đọc được.

Bảng điều khiển chỉ trả lời các yêu cầu có Host là `localhost`, `127.0.0.1`, `::1` hoặc tên máy chủ được [biến môi trường](#biến-môi-trường) cho phép, còn lại trả về 400. Yêu cầu `POST` có kèm `Origin` thì phải cùng nguồn gốc với bảng điều khiển, nếu không trả về 403.

## Liên quan

- [Tệp và thư mục](files.md)
- [Câu hỏi thường gặp](faq.md)
