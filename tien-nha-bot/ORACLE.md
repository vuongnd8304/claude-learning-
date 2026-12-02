# Chạy bot miễn phí 24/7 trên Oracle Cloud

Máy ảo chạy trong trung tâm dữ liệu của Oracle; máy của bạn chỉ dùng lúc cài đặt.
Cài xong thì tắt máy bạn thoải mái, bot vẫn chạy.

Lưu ý: Oracle có thể thu hồi máy miễn phí bị coi là nhàn rỗi 7 ngày. Bot đã tự gửi file sao lưu mỗi Chủ nhật,
nếu máy bị thu hồi thì làm theo mục 6 bên dưới.

**Cần có trước:**

- Đã làm xong mục 1–3 của `README.md` trên máy mình: bot chạy được, `.env` có đủ `BOT_TOKEN`, `GEMINI_API_KEY`,
  `GROUP_ID`, `ADMIN_ID`.
- Code đã nằm trên GitHub, nhánh `main`.
- Thẻ Visa/Mastercard có thanh toán quốc tế. Oracle dùng thẻ để xác minh (có thể giữ tạm một khoản nhỏ rồi hoàn lại).

## 1. Đăng ký tài khoản

1. Vào https://www.oracle.com/cloud/free/ → **Start for free**.
2. Điền email, quốc gia **Vietnam**, xác minh email.
3. **Home Region**: chọn **Singapore** hoặc **Japan East (Tokyo)**.
   Không đổi được về sau, và máy miễn phí chỉ tạo được ở vùng này.
4. Nhập địa chỉ, số điện thoại, thẻ. Chờ email báo tài khoản sẵn sàng (vài phút đến vài giờ).

## 2. Tạo máy ảo

1. Đăng nhập https://cloud.oracle.com → menu ☰ → **Compute** → **Instances** → **Create instance**.
2. **Name**: `tien-nha-bot`.
3. Phần **Image and shape** → **Edit**:
   - **Change image** → **Ubuntu** → **Canonical Ubuntu 24.04** (bản thường, không chọn bản `aarch64`).
   - **Change shape** → **Virtual machine** → **Specialty and previous generation** → **VM.Standard.E2.1.Micro**.
     Phải thấy nhãn **Always Free-eligible**.
4. **Networking**: để mặc định; kiểm tra **Assign a public IPv4 address** đang bật.
5. **Add SSH keys** → **Generate a key pair for me** → bấm **Save private key**.
   Cất file vào `C:\Users\<tên bạn>\.ssh\oracle-tien-nha.key`. Mất file này là không đăng nhập được máy ảo; đừng gửi cho ai.
6. Các phần khác để mặc định → **Create**.
7. Chờ trạng thái **Running** (1–2 phút), chép địa chỉ **Public IP address**.

Báo **Out of capacity** / **Out of host capacity**: vùng đang hết máy miễn phí, thử lại sau vài giờ hoặc hôm sau.

## 3. Kết nối từ Windows

Mở PowerShell:

```powershell
cd $HOME\.ssh
icacls .\oracle-tien-nha.key /inheritance:r /grant:r "$($env:USERNAME):(R)"
ssh -i .\oracle-tien-nha.key ubuntu@<PUBLIC_IP>
```

- Lệnh `icacls` chỉ cần chạy một lần; thiếu nó Windows báo `UNPROTECTED PRIVATE KEY FILE`.
- Lần đầu SSH hỏi `Are you sure you want to continue connecting` → gõ `yes`.
- Dòng nhắc đổi thành `ubuntu@tien-nha-bot:~$` là đã ở trong máy ảo. Gõ `exit` để thoát.

## 4. Thêm bộ nhớ tạm (swap)

Máy Micro chỉ có 1GB RAM; thêm 1GB swap để `apt` và `pip` không bị treo. Chạy trong máy ảo:

```bash
sudo fallocate -l 1G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

## 5. Cài bot

1. **Tắt bot đang chạy trên máy bạn** (Ctrl+C). Hai bản cùng chạy sẽ tranh nhau tin nhắn.
2. Trong cửa sổ SSH, chạy lần lượt các lệnh ở **mục 4 của `README.md`**.
   Ở bước `nano .env`: mở `.env` trên máy bạn, chép toàn bộ, chuột phải để dán vào nano,
   lưu bằng **Ctrl+O** → **Enter**, thoát bằng **Ctrl+X**.
3. Kiểm tra: `journalctl -u tien-nha-bot -f` không có dòng `Error`/`Traceback`; vào nhóm gõ `/sodu` thấy bot trả lời.
   **Ctrl+C** để thôi xem log, `exit` để thoát SSH. Từ đây có thể tắt máy bạn.

Cập nhật code sau này: SSH vào rồi làm **mục 5 của `README.md`**.

## 6. Khi bot im lặng

Vào https://cloud.oracle.com → **Compute** → **Instances**:

- Máy **Running** → SSH vào, xem `journalctl -u tien-nha-bot -n 50` để biết lỗi.
- Máy **Stopped** → bấm **Start**. Bot tự chạy lại.
- Máy biến mất (bị thu hồi) → làm lại mục 2–5, rồi khôi phục dữ liệu từ file sao lưu Chủ nhật gần nhất
  (file `bot-YYYY-MM-DD.db` bot gửi trong chat riêng, tải về máy bạn). Trên máy bạn:

  ```powershell
  scp -i $HOME\.ssh\oracle-tien-nha.key .\bot-YYYY-MM-DD.db ubuntu@<PUBLIC_IP>:/tmp/bot.db
  ```

  Trong máy ảo:

  ```bash
  sudo systemctl stop tien-nha-bot
  sudo install -o tiennha -g tiennha -m 600 /tmp/bot.db /opt/tien-nha/tien-nha-bot/data/bot.db
  sudo systemctl start tien-nha-bot
  ```

  Các khoản ghi sau lần sao lưu đó sẽ mất; dùng file `/baocao` cũ hoặc tin nhắn trong nhóm để ghi lại.
