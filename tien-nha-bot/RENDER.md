# Chạy bot miễn phí 24/7 trên Render + Neon

- **Render**: máy chủ chạy bot (gói Free).
- **Neon**: nơi lưu sổ (Postgres, gói Free) — Render xoá ổ đĩa mỗi lần khởi động lại nên sổ không để trên Render.
- **Ảnh hoá đơn**: Telegram giữ hộ, bot chỉ lưu mã ảnh.
- **cron-job.org**: gọi bot 10 phút/lần để Render không cho bot "ngủ".

> Chỉ chạy **một** bản bot. Khi bot đã chạy trên Render thì **đừng bấm `chay-bot.bat` trên máy nữa**
> (bản trên máy sẽ huỷ webhook, bot trên Render không nhận được tin).

---

## 1. Tạo cơ sở dữ liệu Neon (khoảng 3 phút)

1. Vào https://neon.com → **Sign up** (đăng nhập bằng Google/GitHub được, không cần thẻ).
2. Tạo project: tên `tien-nha-bot`, **Region: AWS Asia Pacific (Singapore)**, Postgres bản mới nhất → **Create**.
3. Trang **Dashboard** → nút **Connect** → chép **Connection string**, dạng:
   ```
   postgresql://neondb_owner:xxxxx@ep-xxxx.ap-southeast-1.aws.neon.tech/neondb?sslmode=require
   ```
   Đây là **DATABASE_URL** — giữ bí mật như token bot.

## 2. Chuyển sổ đang có trên máy lên Neon (bỏ qua nếu muốn bắt đầu sổ trống)

Trên máy, **tắt bot** (đóng cửa sổ đen), mở PowerShell:

```powershell
cd C:\Users\Admin\Desktop\claude_learing\tien-nha-bot
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m bot.migrate "DÁN_DATABASE_URL_VÀO_ĐÂY"
```

Thấy `Đã chuyển: members … dòng, entries … dòng …` là xong. Ảnh hoá đơn cũ nằm trên máy nên sẽ không hiện trong Excel trên Render; ảnh gửi từ giờ thì có.

## 3. Tạo bot trên Render

1. Vào https://render.com → **Get Started** → đăng nhập bằng **GitHub**.
2. **New** → **Blueprint** → chọn repo `claude-learning-` → nhánh có file `render.yaml` → **Connect**.
3. Render hỏi giá trị các biến — dán từ file `.env` trên máy:

   | Biến | Giá trị |
   |---|---|
   | `BOT_TOKEN` | token bot |
   | `GEMINI_API_KEY` | key Gemini |
   | `GROUP_ID` | id nhóm (số âm) |
   | `ADMIN_ID` | id của bạn |
   | `DATABASE_URL` | connection string Neon ở bước 1 |
   | `CHORES_SHEET_URL` | link Google Sheet lịch việc nhà |

4. **Apply** → chờ Render cài đặt (3–5 phút). Trong tab **Logs** thấy dòng
   `Bot chạy kiểu webhook tại https://tien-nha-bot-xxxx.onrender.com` là bot đã chạy.
5. Chép địa chỉ `https://tien-nha-bot-xxxx.onrender.com` (góc trên trang dịch vụ).
6. Vào nhóm gõ `/sodu` thử.

## 4. Giữ bot không ngủ (cron-job.org)

Render Free cho bot "ngủ" sau 15 phút không có ai gọi tới; bot ngủ thì không báo lịch 6h/23h được.

1. Vào https://cron-job.org → **Sign up** (miễn phí) → **Create cronjob**.
2. **URL**: địa chỉ ở bước 3.5 (vd. `https://tien-nha-bot-xxxx.onrender.com/`).
3. **Execution schedule**: **Every 10 minutes** → **Create**.
4. Mở thử địa chỉ đó trên trình duyệt: thấy chữ `ok` là đúng.

---

## Cập nhật code

Push code mới lên GitHub (nhánh Render đang dùng) → Render tự cài lại sau vài phút. Luồng `/chi` đang làm dở lúc đó sẽ mất, gõ lại lệnh là được.

## Sao lưu

Vẫn như cũ: mỗi Chủ nhật 21:00 bot gửi file `bot-YYYY-MM-DD.db` vào chat riêng của admin.
File này mở được bằng bot chạy trên máy (chép thành `data\bot.db`) nếu cần quay về chạy trên máy.

## Muốn quay về chạy trên máy

1. Render → dịch vụ → **Settings** → **Suspend** (tạm dừng).
2. Trên máy, hoặc giữ sổ trên Neon: thêm `DATABASE_URL=...` vào `.env`;
   hoặc dùng sổ SQLite: chép file sao lưu mới nhất thành `data\bot.db`.
3. Bấm đúp `chay-bot.bat`.

## Khi có sự cố

| Hiện tượng | Xử lý |
|---|---|
| Bot im lặng | Render → **Logs** xem lỗi; kiểm tra cron-job.org còn chạy; trên máy có đang mở `chay-bot.bat` không (phải tắt) |
| Logs báo lỗi Postgres / `DATABASE_URL` | Chép lại connection string ở Neon, sửa trong Render → **Environment** |
| Trả lời chậm ~1 phút | Bot vừa ngủ dậy; kiểm tra cron-job.org (job có bị tắt vì lỗi không) |
| Neon báo hết giờ chạy trong tháng | Gói Free 100 giờ máy/tháng; bot nhỏ thường không hết. Nếu hết, sổ tạm khoá tới đầu tháng sau |
