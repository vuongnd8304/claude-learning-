# Bot Telegram chia tiền nhà — Thiết kế

## Mục đích và lý do

Nhà ở chung có nhiều khoản chi (ăn, nhà, quỹ, điện nước…). Hiện ít ai ghi chép: khoản chi bị quên, và khi soát lại thì không nhớ hôm đó những ai dùng, nên chia sai hoặc sót người.

Bot giúp **ghi ngay lúc trả tiền** (khoảng 15 giây, ngay trong nhóm Telegram), lưu rõ **ai tham gia từng khoản**, tự tính mỗi người đang + hay − **theo từng tháng**, và xuất file Excel chi tiết từng ngày khi cần xem.

Thành công = mọi khoản chi được ghi trong ngày, có đủ người tham gia, và cuối tháng không còn ai phải ngồi nhớ lại.

## Mục tiêu

- Ghi khoản chi nhanh: lệnh → ảnh hoá đơn hoặc số tiền → loại → người tham gia.
- Đọc số tiền từ ảnh; người ghi xác nhận trước khi lưu.
- Mỗi khoản đã lưu được đăng tóm tắt vào nhóm (có tên từng người tham gia) để ai bị sót/nhầm thấy ngay.
- Ghi việc trả nợ giữa các thành viên, gắn vào một tháng cụ thể.
- Số dư mỗi tháng độc lập, bắt đầu từ 0; gợi ý ai chuyển cho ai.
- Excel theo tháng: chi tiết từng ngày, có ảnh, tổng theo loại, số dư từng người.
- Chạy 24/7.

## Không làm (bản đầu)

- Google Sheets / xem trực tuyến.
- Ghi chú chữ cho khoản chi.
- Chia không đều (theo tỉ lệ, theo suất).
- Sửa số tiền/loại/người tham gia tại chỗ — thay bằng Xoá rồi ghi lại.
- Một bot phục vụ nhiều nhóm/nhiều nhà.
- Lệnh rời nhà/vô hiệu thành viên.
- Nhắc nhở tự động theo lịch.
- Kết nối ngân hàng, tự phát hiện chuyển khoản.
- Test tự động (quy tắc repo: chỉ viết khi người dùng yêu cầu).

## Phải tránh

- Mất hoặc làm sai sổ — tệ hơn không có bot.
- Số dư tháng này bị trộn với tháng khác.
- Luồng ghi dài/phiền khiến mọi người lại bỏ không ghi.
- Người ngoài nhóm dùng được bot hoặc thấy dữ liệu.
- Một người bấm được nút trong luồng ghi của người khác.

## Ràng buộc

- **Telegram không cho bot lấy danh sách thành viên nhóm** → mỗi người gõ `/join` một lần.
- **Privacy mode:** mặc định bot trong nhóm chỉ nhận lệnh và tin trả lời bot, nên không nhận được ảnh/số tiền gửi sau `/chi`. Phải tắt privacy (BotFather → `/setprivacy` → Disable). Bot bỏ qua và không lưu mọi tin nhắn không thuộc một luồng đang mở.
- Chỉ hoạt động trong **một nhóm** cấu hình sẵn (`GROUP_ID`); mọi chat khác bị bỏ qua (trừ chat riêng với admin để nhận sao lưu).
- Ngày giờ theo **Asia/Ho_Chi_Minh**, kể cả khi máy chủ để UTC.
- Tiền là **số nguyên đồng**, không dùng số thực.
- Máy chủ **Linux luôn bật**: VPS thuê (~50–150k/tháng) hoặc Oracle Cloud Always Free — người dùng chọn lúc triển khai; cài đặt như nhau.
- Python 3.12.

## Các cách đã cân nhắc

**Chỗ chạy bot** — người dùng chọn: cần 24/7 (B hoặc C, quyết lúc triển khai).

| | Cách | Đánh đổi | Kết quả |
|---|---|---|---|
| A | Máy cá nhân | 0đ; máy tắt/ngủ thì bot im, người đang ở quầy không ghi được ngay → "để sau rồi quên" | Loại |
| B | VPS thuê | Luôn bật, ổn định; tốn ~50–150k/tháng | Chọn |
| C | Oracle Cloud Always Free | 0đ, luôn bật; đăng ký cần thẻ, hay hết chỗ | Chọn (thay B) |
| — | Render/Railway miễn phí | Ổ đĩa bị xoá khi khởi động lại → mất sổ | Loại |

**Nơi xem sổ** — người dùng chọn A.

- A. File `.xlsx` tạo khi được gọi, bot gửi vào nhóm. Đơn giản, đúng "file Excel"; mỗi lần xem phải gọi lệnh.
- B. Google Sheets. Luôn mới nhất; thêm cài đặt tài khoản dịch vụ, ảnh trong ô kém gọn. Loại vì vấn đề chính là khâu ghi, không phải khâu xem.

**Số dư** — người dùng chọn mỗi tháng độc lập.

- Cộng dồn qua tháng (đề xuất ban đầu) — không chọn.
- Mỗi tháng bắt đầu từ 0; trả nợ phải ghi rõ cho tháng nào; xem tháng nào gọi tháng đó — **chọn**.

**Đọc ảnh** — quyết định của Claude.

- Gemini qua gói miễn phí Google AI Studio — **chọn**: 0đ, không cần thẻ, đọc tiếng Việt tốt, đủ lượt cho một nhà.
- Claude API — trả phí theo lượt, cần nạp thẻ.
- Tesseract (chạy trong máy) — đọc kém hoá đơn tiếng Việt/in nhiệt.

**Lưu trữ** — quyết định của Claude: SQLite là nguồn dữ liệu; Excel chỉ sinh ra khi gọi `/baocao`. Lý do: xoá/sửa dễ, mở hay sửa file Excel không làm hỏng sổ, không bị khoá file.

## Thiết kế

### Thành viên

- `/join`: đăng ký người gửi (Telegram user id + tên hiển thị). Gõ lại thì cập nhật tên.
- Chỉ người đã `/join` mới dùng được các lệnh khác và mới xuất hiện trong danh sách chọn người tham gia. Người chưa join gõ lệnh → bot nhắc `/join`.

### `/chi` — ghi khoản chi

```
Huân: /chi
Bot:  Gửi ảnh hoá đơn hoặc gõ số tiền
Huân: [ảnh]
Bot:  Đọc được 500.000đ   [Đúng] [Sửa]
Bot:  Loại?  [Ăn] [Nhà] [Quỹ] [Điện nước] [Khác]
Bot:  Ai tham gia?  [✓Huân] [✓Lan] [✓Minh] [✓Tú] [✓Hà]  [Xong]
Bot:  ✅ Huân trả 500k tiền ăn · 02/12
      Huân, Lan, Minh, Tú, Hà · mỗi người 100k
      [Đổi ngày] [Xoá]
```

**Người trả** (người dùng quyết định — được ghi hộ):

- `/chi` hoặc `/chi me` → người trả là người ghi.
- `/chi @abc` → ghi hộ: người trả là thành viên `@abc`. Phải nhận cả mention có username lẫn mention chọn từ danh sách gợi ý của Telegram cho người không có username (entity `text_mention`, mang sẵn user id). `@abc` chưa `/join` hoặc không nhận ra → bot báo, không mở luồng.
- Ghi hộ thì tin tóm tắt có thêm `(Lan ghi hộ)` để người trả thấy.
- `/tra` dùng y hệt: `/tra`, `/tra me`, `/tra @abc` (người trả nợ là `@abc`).

1. **Số tiền:**
   - Ảnh → lưu ảnh, gửi Gemini đọc tổng tiền → `Đọc được …đ [Đúng] [Sửa]`. `Sửa` → gõ số. Đọc thất bại hoặc lỗi mạng → bot báo và hỏi gõ số; ảnh vẫn được giữ.
   - Gõ số: chấp nhận `500000`, `500.000`, `500,000`, `500k`, `1tr`, `1tr2`, `1.5tr`. Không hiểu hoặc ≤ 0 → hỏi lại.
2. **Loại:** Ăn, Nhà, Quỹ, Điện nước, Khác (danh sách cố định trong code). "Quỹ" xử lý như mọi loại khác.
3. **Người tham gia:** nút của mọi thành viên, **mặc định chọn hết**, bấm để bật/tắt. Người trả có thể bỏ chọn chính mình (mua hộ). Không cho `Xong` khi 0 người.
4. **Lưu ngay khi bấm `Xong`** (ngày = hôm nay) và đăng tóm tắt có tên từng người.
5. **`Đổi ngày`** trên tin đã lưu: bot hỏi `dd/mm` (hoặc `dd/mm/yyyy`), cập nhật ngày; tháng tính sổ đi theo ngày mới. Không cho ngày trong tương lai.
6. **`Xoá`**: đánh dấu đã xoá (không xoá cứng), sửa tin thành `🗑 Đã xoá …`. Xoá được bất cứ lúc nào.

Quy tắc chung của mọi luồng:

- Chỉ **người mở luồng** bấm được các nút trong luồng đó. Người khác bấm → thông báo nhỏ "Chỉ Huân thao tác được khoản này", không đổi gì.
- `Đổi ngày`/`Xoá` trên tin đã lưu: **người ghi, người trả hoặc admin (`ADMIN_ID`)** bấm được — để khoản sai vẫn sửa được khi người ghi không xử lý.
- Nhiều người ghi cùng lúc không lẫn nhau (trạng thái theo từng người).
- `/huy` bỏ luồng đang dở; luồng bỏ dở quá 10 phút tự huỷ.

### `/tra` — ghi trả nợ

```
Lan:  /tra
Bot:  Trả cho ai?  [Huân] [Minh] [Tú] [Hà]
Bot:  Cho tháng nào?  [11-2026] [12-2026] [Tháng khác]
Bot:  Số tiền?  [100.000đ]   (hoặc gõ số)
Bot:  💸 Lan trả Huân 100k cho tháng 11-2026 · 03/12   [Xoá]
```

1. Chọn người nhận (mọi thành viên trừ mình).
2. Chọn tháng: nút các tháng mà người trả đang âm, mới nhất trước; `Tháng khác` → gõ `MM` hoặc `MM-YYYY`.
3. Số tiền: gõ số; nếu gợi ý chuyển khoản của tháng đó có cặp người trả → người nhận thì hiện sẵn nút số tiền đó.
4. Lưu, đăng vào nhóm. Ngày ghi = hôm nay (ngày trả thật); tháng tính sổ = tháng đã chọn.
5. Không cần người nhận xác nhận — tin đăng trong nhóm, sai thì báo. Có `Xoá` như khoản chi.

### Cách tính

- **Khoản chi** số tiền `T`, người trả `P`, `n` người tham gia: `share = T // n` (làm tròn xuống tới đồng). Mỗi người tham gia `−share`; `P` được `+share × n`. Phần dư (< n đồng) người trả tự chịu. Tổng số dư luôn bằng 0.
  Ví dụ: Huân trả 500k, 5 người (có Huân) → Huân +400k, 4 người còn lại −100k.
- **Trả nợ** A → B số `X` cho tháng `M`: A `+X`, B `−X` trong tháng `M`.
- **Tháng của một dòng:** khoản chi theo ngày chi; trả nợ theo tháng đã chọn.
- **Số dư tháng M** = tổng mọi dòng chưa xoá thuộc M. Không mang sang tháng khác.
- **Gợi ý chuyển khoản:** lặp ghép người âm nhiều nhất với người dương nhiều nhất, chuyển `min(|âm|, dương)`, đến khi mọi người về 0.
- Một tháng **xong** khi mọi số dư bằng 0.

### `/sodu [tháng]`

- Không đối số → tháng hiện tại. `11` → tháng 11 gần nhất không nằm ở tương lai. `11-2026` → đúng tháng đó. (Cùng cách hiểu cho `/baocao`.)

```
Số dư tháng 12-2026
Huân +300k · Lan 0 · Minh −100k · Tú −100k · Hà −100k
Cần chuyển: Minh → Huân 100k · Tú → Huân 100k · Hà → Huân 100k
⚠ Tháng 11 chưa xong: Minh −50k  (gõ /sodu 11)
```

- Hiện mọi thành viên có dòng trong tháng đó.
- Dòng ⚠ chỉ hiện khi xem tháng hiện tại: mỗi tháng cũ chưa xong một dòng, liệt kê người còn âm. Chỉ nhắc, không cộng số.

### `/baocao [tháng]`

Sinh file `MM-YYYY.xlsx` và gửi vào nhóm. Tháng không có dòng nào → bot báo "Tháng 11-2026 chưa có khoản nào".

```
Ngày  | Người trả  | Loại   | Số tiền | Tham gia             | Mỗi người | Ảnh   | Huân  | Lan   | Minh  | Tú    | Hà
02/12 | Huân       | Ăn     | 500.000 | Huân,Lan,Minh,Tú,Hà  | 100.000   | [ảnh] | +400k | -100k | -100k | -100k | -100k
03/12 | Lan → Huân | Trả nợ | 100.000 |                      |           |       | -100k | +100k |       |       |
...
Tổng chi theo loại:  Ăn … | Nhà … | Quỹ … | Điện nước … | Khác … | Cả tháng …
Số dư cuối tháng     | +300k | 0 | -100k | -100k | -100k
Cần chuyển: Minh → Huân 100k · …
```

- Một sheet; mỗi dòng một khoản chi hoặc trả nợ chưa xoá, sắp theo ngày tăng dần.
- Một cột cho mỗi thành viên có dòng trong tháng; ô = thay đổi số dư của người đó do dòng ấy (người trả kiêm tham gia: `+share × (n−1)`).
- Ảnh: ảnh thu nhỏ chèn trong ô, dòng giãn cao theo ảnh — mở trên điện thoại vẫn thấy.
- Tổng chi theo loại không tính dòng trả nợ.
- Số tiền định dạng kiểu `500.000`.

### Lưu trữ

- SQLite: `data/bot.db`. Ảnh: `data/photos/`.
- Dữ liệu tối thiểu: thành viên (id, tên); dòng sổ (loại chi/trả nợ, tháng `YYYY-MM`, ngày, người trả, người ghi, người nhận, loại chi, số tiền, đường dẫn ảnh, thời điểm tạo, thời điểm xoá, id tin nhắn trong nhóm); người tham gia của từng khoản chi.

### Sao lưu

- Mỗi Chủ nhật bot gửi file `bot.db` vào chat riêng với người quản lý (`ADMIN_ID`). Người quản lý phải nhắn `/start` cho bot một lần để bot gửi được.
- Ảnh không nằm trong bản sao lưu (dung lượng lớn dần); ảnh vẫn có trong các file Excel đã xuất.

### Cấu hình (`.env`, không commit)

`BOT_TOKEN`, `GEMINI_API_KEY`, `GROUP_ID`, `ADMIN_ID`, `GEMINI_MODEL` (tuỳ chọn, có giá trị mặc định). Phải có cách dễ để lấy `GROUP_ID` lần đầu (ví dụ bot ghi log id của nhóm lạ nhắn tới).

### Triển khai

- Máy chủ Ubuntu luôn bật; chạy bằng systemd, tự khởi động lại khi lỗi hoặc khi máy khởi động lại.
- Long polling (không cần tên miền/HTTPS).
- `README.md` hướng dẫn từng bước cho người mới: tạo bot với BotFather, tắt privacy, lấy key Gemini, lấy `GROUP_ID`/`ADMIN_ID`, cài lên VPS hoặc Oracle, cập nhật phiên bản mới.

### Vị trí code

Thư mục `tien-nha-bot/` trong repo này. `.env` và `data/` không commit.

### Kiểm thử

Không viết/chạy test tự động trừ khi người dùng yêu cầu (quy tắc repo). Thử tay trong một nhóm Telegram thử trước khi đưa vào nhóm nhà.

## Để người xây quyết

- Cấu trúc file/module, schema SQLite chi tiết.
- Thư viện (gợi ý: `python-telegram-bot`, `openpyxl` + `Pillow`, SDK Gemini chính thức), model Gemini mặc định, prompt đọc hoá đơn.
- Cách lấy `GROUP_ID`, xử lý trùng tên hiển thị, kích thước ảnh trong Excel, câu chữ tin nhắn.

## Các quyết định Claude tự đưa ra (người dùng kiểm tra)

- Python + SQLite, Excel sinh khi gọi.
- Gemini miễn phí để đọc ảnh.
- Tắt privacy mode của bot.
- Lưu ngay khi bấm `Xong` (không thêm bước xác nhận); đổi ngày và xoá làm sau trên tin đã lưu.
- Không có "sửa" tại chỗ: Xoá rồi ghi lại.
- Phần dư khi chia lẻ người trả chịu.
- Trả nợ không cần người nhận xác nhận.
- Người ghi, người trả và admin đều xoá/đổi ngày được một khoản.
- `/tra @abc` ghi hộ giống `/chi @abc`.
- `/sodu` có gợi ý chuyển khoản và dòng nhắc tháng cũ chưa xong.
- Sao lưu `bot.db` hằng tuần vào chat riêng của admin.
- Luồng bỏ dở tự huỷ sau 10 phút.
