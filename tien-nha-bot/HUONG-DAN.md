# Hướng dẫn cài và dùng bot chia tiền nhà

Làm lần lượt từ Bước 1 đến Bước 9. Thư viện Python đã cài sẵn trong `tien-nha-bot\.venv`.

> **Không gửi token bot hay key Gemini cho bất kỳ ai** (kể cả dán vào chat). Ai có token là điều khiển được bot.

---

## Bước 1. Tạo bot với BotFather

1. Mở Telegram, ô tìm kiếm gõ `BotFather` → chọn **@BotFather** (có tích xanh) → bấm **Start**.
2. Gõ `/newbot` → gửi.
3. BotFather hỏi **tên hiển thị** → gõ ví dụ `Tiền Nhà` → gửi.
4. BotFather hỏi **username** → gõ tên **kết thúc bằng `bot`**, ví dụ `tiennha_vuong_bot` → gửi.
   Báo `Sorry, this username is already taken` → thử tên khác.
5. BotFather trả về tin có dòng:
   ```
   Use this token to access the HTTP API:
   7123456789:AAH-xxxxxxxxxxxxxxxxxxxxxxxxxxxxx
   ```
   Chuỗi `7123456789:AAH-...` là **TOKEN**. Bấm vào để chép, dán tạm vào Notepad.

## Bước 2. Privacy của bot (để mặc định)

Các bước ghi chi tiêu làm trong **chat riêng với bot**, nhóm chỉ nhận lệnh và kết quả, nên để privacy **bật (mặc định)**:
bot không đọc được tin nhắn thường của cả nhà.

- Nếu trước đó đã tắt (Disable) thì bật lại: BotFather → `/setprivacy` → chọn bot → **Enable**,
  rồi xoá bot khỏi nhóm và thêm lại.
- Nếu trong nhóm có **nhiều bot** và bot này không phản hồi lệnh: gõ lệnh kèm tên bot, ví dụ `/chi@tiennha_vuong_bot`.

## Bước 3. Thêm gợi ý lệnh (nên làm)

1. Gõ `/setcommands` → chọn bot.
2. Dán nguyên đoạn dưới → gửi:
   ```
   join - Đăng ký
   chi - Ghi khoản chi
   tra - Ghi trả nợ
   sodu - Xem số dư tháng
   baocao - Xuất Excel tháng
   timkiem - Xem và xoá các khoản đã ghi
   xoa - Chọn khoản để xoá
   lich - Lịch việc nhà hôm nay (lich mai: ngày mai)
   huy - Huỷ thao tác đang làm
   ```

## Bước 4. Lấy key Gemini (để bot đọc ảnh hoá đơn)

Không lấy được key cũng không sao: bỏ qua bước này, bot vẫn chạy, chỉ là luôn phải gõ số tiền.

1. Mở https://aistudio.google.com/apikey , đăng nhập Gmail.
   Lần đầu có thể hiện bảng điều khoản → tích đồng ý → **Continue**.
2. Nếu đang mở khung **Import projects** ("No projects found") → bấm **X** góc trên bên phải để đóng.
   Khung này chỉ để nhập project có sẵn; tài khoản mới thì trống là bình thường.
3. Ở trang **API keys**, bấm nút **Create API key** (góc trên bên phải).
4. Trong hộp hiện ra:
   - Ô tên key (**Name your key**): gõ `tien-nha-bot`.
   - Ô chọn project (**Choose an imported project**): bấm vào → chọn **Create project** (hoặc **+ Create a new project**)
     → đặt tên `tien-nha-bot` → **Create project**.
   - Bấm **Create key**.
5. Key hiện ra dạng `AIzaSy...` → bấm biểu tượng chép (📋), dán tạm vào Notepad cạnh token.
   Lỡ đóng hộp thì key vẫn nằm trong danh sách API keys, bấm vào để xem lại.

Không thấy nút **Create project** trong ô chọn project:
mở https://console.cloud.google.com/projectcreate , đặt tên `tien-nha-bot` → **Create**, chờ 1 phút,
quay lại trang API keys → **Create API key** → chọn project `tien-nha-bot` trong danh sách.

> Chữ trên giao diện Google hay đổi; tìm nút có nghĩa tương tự nếu không khớp từng chữ.

## Bước 5. Thêm bot vào nhóm nhà

1. Mở nhóm → bấm **tên nhóm** trên cùng → **Thêm thành viên** (Add members).
2. Tìm `tiennha_vuong_bot` (username ở Bước 1) → chọn → **Thêm**.

Nếu bot đã ở trong nhóm từ **trước** Bước 2: xoá bot khỏi nhóm rồi thêm lại.

Để bot tự xoá tin `/chi`, `/tra` cho nhóm gọn: tên nhóm → **Administrators** (Quản trị viên) → **Add admin** →
chọn bot → chỉ bật **Delete messages** → **Save**. Không làm thì tin lệnh vẫn nằm lại trong nhóm, bot vẫn chạy bình thường.

## Bước 6. Tạo file `.env`

1. Mở **File Explorer**, dán vào thanh địa chỉ rồi Enter:
   ```
   C:\Users\Admin\Desktop\claude_learing\tien-nha-bot
   ```
2. Bật hiện file ẩn: Windows 11 **View → Show → Hidden items**; Windows 10 tab **View** → tích **Hidden items**.
   Bật thêm đuôi file: Windows 11 **View → Show → File name extensions**; Windows 10 tích **File name extensions**.
3. Chuột phải `.env.example` → **Copy** → chuột phải chỗ trống → **Paste** → được `.env - Copy.example`.
4. Chuột phải file đó → **Rename** → gõ đúng `.env` → Enter → Windows hỏi đổi đuôi → **Yes**.
   (Windows không cho đặt tên? Gõ `.env.` — có dấu chấm cuối — Windows tự bỏ dấu chấm đó.)
5. Chuột phải `.env` → **Open with** → **Notepad**. Sửa thành (dán thứ của bạn, **không có dấu cách** quanh `=`):
   ```
   BOT_TOKEN=7123456789:AAH-xxxxxxxxxxxxxxxxxxxxxxxxxxxxx
   GEMINI_API_KEY=AIzaSyxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
   GROUP_ID=0
   ADMIN_ID=0
   ```
   Không có key Gemini thì để `GEMINI_API_KEY=` trống.
6. **Ctrl+S** lưu, đóng Notepad.

## Bước 7. Chạy bot và lấy ID

1. Trong thư mục đó, **bấm đúp `chay-bot.bat`**. Cửa sổ đen hiện `Bat bot...` và đứng yên là bot đang chạy.
2. Vào **nhóm nhà**, gõ `/id`. Bot trả lời:
   ```
   chat_id=-1001234567890
   user_id=987654321
   ```
   Chép số `chat_id` (số âm, **giữ dấu trừ**) → đây là **GROUP_ID**.
3. Bấm vào tên bot → **Send message** (chat riêng) → gõ `/id`. Chép số `user_id` → đây là **ADMIN_ID**.
4. Mở lại `.env` bằng Notepad, sửa:
   ```
   GROUP_ID=-1001234567890
   ADMIN_ID=987654321
   ```
   **Ctrl+S**.
5. **Đóng cửa sổ đen**, rồi **bấm đúp `chay-bot.bat` lại** (bot chỉ đọc `.env` lúc khởi động).
6. Trong chat riêng với bot gõ `/start` → bot đáp "Đã kết nối với bot… Bạn là admin: file sao lưu hằng tuần sẽ gửi vào đây."
   Mỗi Chủ nhật 21:00 bạn nhận file sao lưu ở đây — **đừng xoá các file này**.

## Bước 8. Cho bot chạy suốt

1. **Không cho máy ngủ:** `Win+I` → **System** → **Power & battery** → **Screen and sleep** →
   mục *When plugged in, put my device to sleep after* → **Never**. Tắt màn hình thì không sao.
2. **Bật máy là bot tự chạy:** `Win+R` → gõ `shell:startup` → Enter → chuột phải chỗ trống →
   **New → Shortcut** → **Browse** → chọn `C:\Users\Admin\Desktop\claude_learing\tien-nha-bot\chay-bot.bat`
   → **Next** → **Finish**.
3. Cửa sổ đen **thu nhỏ được, đóng là bot tắt**.
4. Chỉ mở **một** cửa sổ bot. Hai cửa sổ cùng chạy sẽ báo lỗi `Conflict` và bot chập chờn.

## Bước 9. Dùng hằng ngày

**Nguyên tắc:** các bước dài (gửi ảnh, chọn loại, chọn người) làm trong **chat riêng với bot**.
Nhóm chỉ nhận **một tin kết quả**.

**Mỗi người làm một lần:**

1. Gõ `/join` trong nhóm (bot đáp "Đã đăng ký …"). Ai chưa join sẽ không có tên trong danh sách chia.
2. Bấm vào tên bot → **Send message** → bấm **Start**. Thiếu bước này bot không nhắn riêng được cho bạn.

### Ghi nhanh một dòng (không cần bấm nút)

```
/chi [người trả] <số tiền> <loại> [người cùng dùng]
```

| Gõ | Nghĩa |
|---|---|
| `/chi 160k tienan` | Mình trả 160k tiền ăn, **cả nhà** cùng dùng |
| `/chi me 160k tienan @lan@minh` | Mình trả, chia cho **mình + Lan + Minh** |
| `/chi @lan 500k diennuoc` | Lan trả (mình ghi hộ) 500k điện nước, cả nhà |
| `/chi @lan 90k an @minh` | Lan trả, chia cho **Lan + Minh** |

- Người trả: bỏ trống hoặc `me` = mình; `@tên` = ghi hộ người đó. Người trả luôn được tính vào phần chia.
- Loại (gõ không dấu, có/không chữ `tien`): `an`, `nha`, `quy`, `diennuoc` (hoặc `dien`, `nuoc`), `khac`.
- Người cùng dùng: `@a@b@c` hoặc `@a @b @c`. Người không có username: gõ `@` rồi chọn tên trong gợi ý.
  Bỏ trống = cả nhà.
- Gõ trong nhóm hay chat riêng đều được; kết quả lên nhóm ngay, tin lệnh tự xoá (nếu bot có quyền xoá tin).
- Sai thì bấm **Xoá** trên tin kết quả rồi ghi lại.

### Ghi khoản chi từng bước — `/chi`

Dùng khi muốn **gửi ảnh hoá đơn** hoặc chọn người bằng nút.

1. Gõ `/chi` **trong nhóm** hoặc **trong chat riêng với bot**. Gõ trong nhóm thì bot **nhắn riêng cho bạn ngay**
   và xoá tin `/chi` khỏi nhóm — bấm thông báo của bot để vào chat riêng.
   (Chưa bấm Start với bot bao giờ thì bot trả nút **Ghi trong chat riêng** → bấm → **Start**; chỉ lần đầu.)
2. Gửi **ảnh hoá đơn**, hoặc **gõ số tiền**: `500k`, `1tr2` (= 1.200.000), `150000`, `150.000`.
3. Gửi ảnh thì bot báo `Đọc được 500.000đ` → đúng bấm **Đúng**, sai bấm **Sửa** rồi gõ số.
4. Chọn loại: **Ăn / Nhà / Quỹ / Điện nước / Khác**.
5. Danh sách người tham gia **đã chọn sẵn tất cả** (có dấu ✓). Bấm tên ai **không** tham gia để bỏ ✓ → **Xong**.
6. Bot gửi kết quả **vào nhóm**, chat riêng báo "Đã gửi vào nhóm." kèm nút **↩️ Về nhóm** (bấm để quay lại nhóm):
   ```
   ✅ Huân trả 500k tiền ăn · 02/12
   Huân, Lan, Minh, Tú, Hà · mỗi người 100k
   [Đổi ngày] [Xoá]
   ```
   Mọi người xem, ai bị sót/nhầm thì báo ngay.

Biến thể:

- `/chi @lan` — Lan trả tiền, bạn ghi hộ (tin sẽ có dòng "(… ghi hộ)").
  Người không có username: gõ `/chi @` rồi chọn tên trong gợi ý Telegram hiện ra.
- Mua hộ (mình trả nhưng không dùng): ở bước 5 bỏ ✓ tên mình.
- Quên ghi hôm trước: bấm **Đổi ngày** trên tin trong nhóm → bot nhắn riêng cho bạn → gõ `30/11`.
  Tin trong nhóm tự cập nhật, khoản chuyển sang đúng tháng của ngày đó.
- Ghi sai: bấm **Xoá** trên tin trong nhóm rồi ghi lại. Người ghi, người trả hoặc admin mới xoá/đổi được.
- Đang làm dở muốn bỏ: gõ `/huy` trong chat riêng. Bỏ quá 10 phút bot tự huỷ.

### Ghi trả nợ — `/tra`

1. Gõ `/tra` trong nhóm hoặc chat riêng (giống `/chi`, bot nhắn riêng luôn). Ghi hộ Lan trả: `/tra @lan`.
2. Chọn **người nhận tiền**.
3. Chọn **tháng** đang trả (bot chỉ hiện các tháng bạn còn nợ; tháng khác bấm **Tháng khác** rồi gõ `11` hoặc `11-2026`).
4. Bấm nút số tiền bot gợi ý, hoặc gõ số.
5. Bot gửi vào nhóm: `💸 Lan trả Huân 100k cho tháng 11-2026 · 03/12`.

### Xem lại và xoá khoản đã ghi — `/xoa` hoặc `/timkiem`

**Nhanh nhất: gõ `/xoa`** → bot mở danh sách các khoản tháng này trong chat riêng, chọn bằng nút:

- Bấm **số** của khoản để chọn (hiện ✅), bấm lại để bỏ chọn — **chọn được nhiều khoản**, kể cả ở nhiều trang.
- Bấm **🗑 Xoá N khoản đã chọn** → bot liệt kê lại các khoản sẽ xoá → **🗑 Xoá N khoản**. (**Bỏ chọn** để chọn lại.)
- **◀ tháng trước / tháng sau ▶** → đổi tháng.
- **◀ Trước / Sau ▶** → trang sau nếu nhiều hơn 10 khoản.
- Admin có thêm nút **🗑 Xoá cả tháng** (bot hỏi lại trước khi xoá).

`/xoa` và `/timkiem` giống nhau; muốn lọc sẵn thì gõ thêm:
```
/timkiem [tháng] [chi|tra] [@người]
```

| Gõ | Hiện ra |
|---|---|
| `/timkiem` | Tháng này, cả chi lẫn trả nợ, **của mình** |
| `/timkiem 11 chi` | Các khoản chi tháng 11 của mình |
| `/timkiem tra` | Các lần trả nợ tháng này của mình |
| `/timkiem @lan` | (Admin) các khoản của Lan |

- "Của mình" = khoản mình **ghi** hoặc mình **trả**. **Admin** gõ `/timkiem` thấy của **mọi người**; thêm `me` để chỉ xem của mình.
- Gõ trong nhóm hay chat riêng đều được; danh sách luôn hiện **trong chat riêng** (người khác không thấy).
- Mỗi trang 10 khoản, có nút **◀ Trước / Sau ▶**. Bấm **số** để chọn (✅, chọn được nhiều) → **🗑 Xoá N khoản đã chọn** → xác nhận.
  Tin kết quả trong nhóm tự đổi thành "🗑 Đã xoá: …".

### Xem số dư — `/sodu`

Gõ ở đâu bot trả lời ở đó: gõ trong nhóm thì cả nhà cùng thấy, gõ trong chat riêng thì chỉ mình thấy.
- `/sodu` — tháng này. `/sodu 11` — tháng 11. `/sodu 11-2026` — đúng tháng đó.
  ```
  Số dư tháng 12-2026
  Huân +300k · Lan 0 · Minh −100k · Tú −100k · Hà −100k
  Cần chuyển: Minh → Huân 100k · Tú → Huân 100k · Hà → Huân 100k
  ⚠ Tháng 11-2026 chưa xong: Minh −50k  (gõ /sodu 11-2026)
  ```
- **+** là được nhận lại, **−** là phải trả. Mỗi tháng tính riêng, không cộng dồn sang tháng sau.
- Chuyển khoản xong thì **nhớ ghi `/tra`**, số dư mới về 0.

### Xuất Excel — `/baocao`

- `/baocao` (tháng này) hoặc `/baocao 11` → bot gửi file `11-2026.xlsx` vào nhóm, mở được trên điện thoại.
- File có: từng khoản theo ngày, ảnh hoá đơn, mỗi người +/− bao nhiêu từng dòng, tổng theo loại, số dư cuối tháng, ai cần chuyển cho ai.

### Cách chia tiền

Số tiền chia đều cho những người có ✓. Người trả được cộng phần của những người khác.
Ví dụ Huân trả 500k, 5 người cùng ăn (có Huân): mỗi người 100k → Huân **+400k**, 4 người kia mỗi người **−100k**.
Chia lẻ (100k cho 3 người) thì làm tròn xuống tới đồng, vài đồng dư người trả chịu.

---

## Lịch việc nhà (báo tự động)

Bot đọc bảng phân công trong Google Sheet và báo vào nhóm:

- **6:00 sáng:** việc nhà **hôm nay** (ai nấu, rửa bát, quét lau, giặt phơi, ai nghỉ).
- **23:00 tối:** việc nhà **ngày mai**.
- Chủ nhật: báo dòng ghi chú trong sheet (vd. "Chủ nhật ăn lẩu").
- Xem bất cứ lúc nào: `/lich` (hôm nay), `/lich mai` (ngày mai).

**Cài một lần:**

1. Google Sheet → **Share** → *General access* chọn **Anyone with the link** (Viewer).
2. Mở `.env` bằng Notepad, thêm dòng (dán link sheet của bạn):
   ```
   CHORES_SHEET_URL=https://docs.google.com/spreadsheets/d/....../edit?gid=0#gid=0
   ```
3. Lưu, đóng cửa sổ đen, bấm đúp `chay-bot.bat` lại. Gõ `/lich` thử.

**Sửa lịch:** sửa thẳng trong Google Sheet, bot tự đọc bản mới ở lần báo sau — không cần chạy lại bot.
Giữ nguyên khung bảng "Theo ngày": hàng tiêu đề bắt đầu bằng ô `Thứ`, các hàng `Thứ 2` … `Thứ 7`
(muốn thêm cột việc mới thì cứ thêm cột vào hàng tiêu đề).

---

## Dành cho admin

Admin là người có `user_id` = `ADMIN_ID` trong `.env`.

- **Xoá một khoản bất kỳ:** bấm **Xoá** trên tin kết quả trong nhóm (admin xoá được khoản của mọi người).
- **Xoá hết một tháng** (vd. dọn dữ liệu thử): gõ `/xoathang 12` (hoặc `/xoathang 12-2026`; bỏ trống = tháng này),
  bot hỏi "Xoá hết N khoản…?" → bấm **🗑 Xoá hết** (hoặc **Huỷ**).
  - Các khoản bị đánh dấu đã xoá: không còn tính vào `/sodu`, `/baocao`; tin kết quả trong nhóm đổi thành "🗑 Đã xoá: …".
  - Danh sách thành viên giữ nguyên, không ai phải `/join` lại.
  - Nên gõ trong **chat riêng** với bot để nhóm không thấy.
  - Lỡ tay: dữ liệu vẫn nằm trong `data\bot.db` (chỉ bị đánh dấu xoá); nhờ người cài khôi phục, hoặc dùng file sao lưu Chủ nhật.
- **Xem nhật ký hoạt động:** gõ `/nhatky` trong **chat riêng** với bot (30 dòng gần nhất), hoặc `/nhatky 100`.
  Ghi lại: ai `/join`, ai ghi khoản chi / trả nợ (nội dung đầy đủ), ai đổi ngày (ngày cũ → mới),
  ai **xoá** khoản nào (kèm nội dung khoản bị xoá), ai xoá cả tháng. Mỗi dòng có giờ và mã khoản `#số`.
  Nhật ký nằm trong `bot.db`, có luôn trong file sao lưu Chủ nhật; chỉ ghi từ lúc có tính năng này trở đi.

---

## Khi có sự cố

| Hiện tượng | Cách xử lý |
|---|---|
| Bot không trả lời gì trong nhóm | Cửa sổ đen còn mở không? Máy có ngủ không? `GROUP_ID` đúng chưa (gõ `/id` lại)? |
| Bấm "Đổi ngày" báo "Mở chat riêng với bot…" | Người đó chưa bấm **Start** trong chat riêng với bot |
| Ghi xong nhưng chat riêng báo "chưa gửi được vào nhóm" | `GROUP_ID` sai hoặc bot bị xoá khỏi nhóm; khoản vẫn đã lưu, xem bằng `/sodu` |
| Bot không phản hồi lệnh trong nhóm (có nhiều bot) | Gõ kèm tên bot: `/chi@tiennha_vuong_bot` |
| "Bạn chưa đăng ký" | Người đó gõ `/join` |
| "Không tìm thấy @abc" | Người đó chưa `/join`, hoặc gõ sai username |
| Bot luôn bảo gõ số tay | Chưa có/sai `GEMINI_API_KEY`, hoặc hết lượt miễn phí trong ngày (đặt lại khoảng 14–15h giờ VN) |
| "Luồng đã hết hạn" | Bot vừa khởi động lại hoặc quá 10 phút; gõ lại lệnh |
| Cửa sổ đen báo `Conflict` | Đang chạy 2 cửa sổ bot; đóng bớt một |
| Cửa sổ đen báo `Thiếu BOT_TOKEN` | `.env` chưa có token, hoặc file tên sai (phải đúng `.env`, không phải `.env.txt`) |
| Cửa sổ đen báo `Error`/`Traceback` và chạy lại liên tục | Chụp màn hình (che token) gửi người cài |
| Nhóm đổi thành supergroup, bot im | `chat_id` đổi: gõ `/id` trong nhóm, sửa `GROUP_ID`, chạy lại bot |

Dữ liệu nằm ở `tien-nha-bot\data\` (`bot.db` và thư mục `photos`). **Đừng xoá thư mục này.**
Khôi phục từ file sao lưu: đóng bot → chép file `bot-YYYY-MM-DD.db` vào `data\`, đổi tên thành `bot.db` → chạy lại bot.
