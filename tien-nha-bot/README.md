# Bot chia tiền nhà

Bot Telegram ghi khoản chi và trả nợ trong nhóm nhà ở chung, tính mỗi người + hay − theo từng tháng, xuất Excel.
Thiết kế: `docs/superpowers/specs/2026-12-02-tien-nha-bot-design.md`.

## Lệnh

| Lệnh | Việc |
|---|---|
| `/join` | Đăng ký (mỗi người một lần) |
| `/chi`, `/chi me`, `/chi @abc` | Ghi khoản chi (của mình / ghi hộ @abc) |
| `/tra`, `/tra @abc` | Ghi trả nợ, chọn tháng được trả |
| `/sodu [tháng]` | Số dư + ai cần chuyển cho ai (`/sodu 11`, `/sodu 11-2026`) |
| `/baocao [tháng]` | Gửi file Excel của tháng |
| `/huy` | Bỏ luồng đang làm dở |
| `/id` | Xem id chat/người (dùng khi cài đặt) |

## 1. Tạo bot

1. Nhắn [@BotFather](https://t.me/BotFather): `/newbot`, đặt tên, nhận **token**.
2. `/setprivacy` → chọn bot → **Disable** (để bot nhận ảnh/số tiền gửi sau `/chi`).
3. `/setcommands` → chọn bot → dán:
   ```
   join - Đăng ký
   chi - Ghi khoản chi
   tra - Ghi trả nợ
   sodu - Xem số dư tháng
   baocao - Xuất Excel tháng
   huy - Huỷ thao tác đang làm
   ```

## 2. Lấy key Gemini (đọc ảnh hoá đơn)

Vào https://aistudio.google.com/apikey → Create API key. Gói miễn phí đủ cho vài ảnh mỗi ngày.
Bỏ trống key thì bot vẫn chạy, chỉ là luôn bắt gõ số tay.

## 3. Chạy thử trên máy

```bash
cd tien-nha-bot
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # Linux/macOS: cp .env.example .env
```

Điền `BOT_TOKEN`, `GEMINI_API_KEY` vào `.env`, rồi `python -m bot.main`.

- Thêm bot vào nhóm, gõ `/id` trong nhóm → `chat_id` là `GROUP_ID` (số âm).
- Nhắn riêng `/id` cho bot → `user_id` là `ADMIN_ID`.
- Điền hai số vào `.env`, tắt bot (Ctrl+C), chạy lại. Admin nhắn riêng `/start` cho bot để nhận sao lưu.

## 4. Chạy 24/7 trên máy chủ

Dùng VPS thuê hoặc Oracle Cloud Always Free, cài **Ubuntu 24.04**.
Chưa có máy chủ? Làm theo [ORACLE.md](ORACLE.md) để tạo máy miễn phí trên Oracle,
hoặc [RENDER.md](RENDER.md) để chạy miễn phí trên Render + Neon (không cần máy chủ riêng).

SSH vào rồi chạy từng dòng:

```bash
sudo apt update && sudo apt install -y python3-venv git
sudo useradd -r -s /usr/sbin/nologin tiennha
sudo mkdir /opt/tien-nha && sudo chown tiennha: /opt/tien-nha
sudo -u tiennha git clone https://github.com/vuongnd8304/claude-learning-.git /opt/tien-nha
sudo -u tiennha python3 -m venv /opt/tien-nha/tien-nha-bot/.venv
sudo -u tiennha /opt/tien-nha/tien-nha-bot/.venv/bin/pip install -r /opt/tien-nha/tien-nha-bot/requirements.txt
sudo -u tiennha nano /opt/tien-nha/tien-nha-bot/.env    # dán nội dung .env đã chạy được ở bước 3
sudo cp /opt/tien-nha/tien-nha-bot/deploy/tien-nha-bot.service /etc/systemd/system/
sudo systemctl enable --now tien-nha-bot
journalctl -u tien-nha-bot -f                           # xem log, Ctrl+C để thoát
```

Repo riêng tư thì `git clone` hỏi đăng nhập GitHub: tên tài khoản + Personal Access Token làm mật khẩu.
Chỉ chạy **một** bản bot cùng lúc: tắt bản trên máy trước khi bật trên máy chủ.

## 5. Cập nhật phiên bản mới

```bash
sudo -u tiennha git -C /opt/tien-nha pull
sudo -u tiennha /opt/tien-nha/tien-nha-bot/.venv/bin/pip install -r /opt/tien-nha/tien-nha-bot/requirements.txt
sudo systemctl restart tien-nha-bot
```

`.env` và `data/` không nằm trong git nên `git pull` không đụng tới.

## 6. Sao lưu và khôi phục

- Mỗi Chủ nhật 21:00 bot gửi file `bot-YYYY-MM-DD.db` vào chat riêng của admin.
- Khôi phục: `sudo systemctl stop tien-nha-bot`, chép file đó thành `/opt/tien-nha/tien-nha-bot/data/bot.db`,
  `sudo chown tiennha: /opt/tien-nha/tien-nha-bot/data/bot.db`, rồi `sudo systemctl start tien-nha-bot`.
- Ảnh hoá đơn **không** nằm trong bản sao lưu; ảnh vẫn có trong các file Excel đã xuất.

## 7. Thử tay trước khi dùng thật (nhóm thử)

- [ ] Mọi người `/join`.
- [ ] `/chi` gửi ảnh hoá đơn → bấm Đúng → chọn loại → bỏ chọn một người → Xong.
- [ ] `/chi` gõ `500k`; gõ `1tr2`; gõ chữ linh tinh (bot hỏi lại).
- [ ] `/chi @abc` (ghi hộ) → tin có dòng "(… ghi hộ)".
- [ ] Người khác bấm nút trong luồng của mình → bot báo "Chỉ … thao tác được".
- [ ] `Đổi ngày` sang ngày tháng trước → khoản chuyển sang `/sodu` tháng trước.
- [ ] `Xoá` một khoản → số dư cập nhật.
- [ ] `/tra` → chọn người, chọn tháng, bấm nút số tiền gợi ý.
- [ ] `/sodu`, `/sodu 11`, `/baocao` → mở file Excel trên điện thoại.
- [ ] Tắt bot giữa luồng `/chi`, bật lại, bấm nút cũ → "Luồng đã hết hạn".

## Lưu ý

- Gói miễn phí Gemini có giới hạn lượt/ngày; hết lượt bot sẽ bảo gõ số tay.
  Muốn nhiều lượt hơn: đặt `GEMINI_MODEL` sang một model Flash-Lite trong `.env`.
- Ở gói miễn phí, Google có thể dùng ảnh gửi lên để cải thiện sản phẩm.
