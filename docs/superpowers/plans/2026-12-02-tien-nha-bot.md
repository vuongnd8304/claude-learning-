# Bot Telegram chia tiền nhà — Kế hoạch triển khai

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **Quy tắc repo (CLAUDE.md, đè lên TDD của skill):** KHÔNG viết hoặc chạy test, self-check, assert, hay lệnh "verification" nào trừ khi người dùng yêu cầu rõ. Mỗi task chỉ gồm: làm → commit. Bảng ví dụ trong task là **yêu cầu hành vi** code phải đúng, không phải test để viết.

**Goal:** Bot Telegram cho một nhóm nhà ở chung ghi khoản chi/trả nợ, tính số dư từng người theo tháng, xuất Excel theo tháng.

**Architecture:** Python 3.12 + `python-telegram-bot` (long polling, ConversationHandler cho từng luồng). SQLite là nguồn dữ liệu duy nhất; logic tính tiền là hàm thuần trong `ledger.py`; Excel sinh ra khi gọi `/baocao`. Gemini đọc tổng tiền từ ảnh, luôn có bước người dùng xác nhận.

**Tech Stack:** `python-telegram-bot[job-queue]>=21.6`, `google-genai>=1.0`, `openpyxl`, `Pillow`, `python-dotenv`, `tzdata`. SQLite qua `sqlite3` chuẩn.

**Spec:** `docs/superpowers/specs/2026-12-02-tien-nha-bot-design.md` — người thực hiện đọc cả spec và plan.

## Global Constraints

- Python 3.12; máy chủ Ubuntu 24.04 (có sẵn Python 3.12). Kiểu `X | None`, `dataclass`.
- Chỉ dùng đúng 6 thư viện ở Tech Stack. Không thêm.
- Tiền là `int` (đồng) ở mọi nơi lưu/tính. Không `float` trong sổ (dùng `Decimal` khi parse `1.5tr` nếu cần).
- Mọi "hôm nay"/"bây giờ" đi qua `dates.today_vn()` / `datetime.now(VN)` với `VN = ZoneInfo("Asia/Ho_Chi_Minh")`. Không gọi `date.today()` hay `datetime.now()` không có tz.
- Loại chi cố định, đúng thứ tự: `["Ăn", "Nhà", "Quỹ", "Điện nước", "Khác"]`.
- Tháng sổ: khoản chi = tháng của ngày chi; trả nợ = tháng người dùng chọn. Không mang số dư sang tháng khác.
- Bot chỉ phản hồi trong chat `GROUP_ID`; ngoại lệ: `/id` ở mọi chat, `/start` trong chat riêng của `ADMIN_ID`.
- Mọi câu chữ bot gửi bằng tiếng Việt.
- `.env`, `data/`, `.venv/` không bao giờ commit.
- Code nằm trong `tien-nha-bot/`; chạy bằng `python -m bot.main` từ thư mục đó.

## Review Focus

Năm tình huống spec ngầm đòi hỏi mà dễ hỏng nhất khi dùng thật (mỗi dòng đã thành yêu cầu trong task sở hữu):

1. **Hai người cùng `/chi` một lúc, hoặc người thứ ba bấm nút của người khác** → không lẫn luồng; người bấm nhầm nhận "Chỉ {tên} thao tác được khoản này". (Task 6 `owner_guard`, Task 7/8 per-user conversation)
2. **Bot khởi động lại giữa luồng** (deploy, crash) → bấm nút cũ trả lời "Luồng đã hết hạn, gõ lại lệnh", không im lặng, không lưu nửa vời; nút `Đổi ngày`/`Xoá` trên tin đã lưu vẫn chạy vì dựa vào DB. (Task 6 `stale_button`, Task 7)
3. **Gemini lỗi/timeout/hết lượt, hoặc ảnh không phải hoá đơn** → bot báo và cho gõ số, ảnh vẫn giữ; không bao giờ lưu số đọc từ ảnh khi chưa bấm `Đúng`. (Task 4, Task 7)
4. **Ranh giới tháng và múi giờ:** chi lúc 00:30 ngày 1 giờ VN (máy chủ UTC còn ngày cũ) → vào tháng mới; `Đổi ngày` từ 01/12 về 30/11 → khoản chuyển sang sổ tháng 11. (Task 1 `dates`, Task 2 `change_day`)
5. **Thành viên không có username Telegram** → vẫn ghi hộ được qua mention chọn từ gợi ý (`text_mention`); trùng tên hiển thị không làm sai người. (Task 6 `resolve_payer`, mọi chỗ định danh bằng `user_id`)

---

## File Structure

```
tien-nha-bot/
  requirements.txt        # 6 thư viện
  .env.example            # BOT_TOKEN, GEMINI_API_KEY, GROUP_ID, ADMIN_ID, GEMINI_MODEL
  .gitignore              # data/ .venv/ __pycache__/ .env
  README.md               # hướng dẫn cài + thử tay (Task 9)
  deploy/tien-nha-bot.service
  bot/
    __init__.py
    config.py             # đọc .env → Config
    models.py             # Member, Entry, CATEGORIES
    money.py              # parse/format tiền
    dates.py              # VN tz, parse tháng/ngày
    ledger.py             # tính delta, số dư, gợi ý chuyển khoản (thuần)
    db.py                 # SQLite
    ocr.py                # Gemini đọc tổng tiền
    excel.py              # sinh file tháng
    common.py             # helper dùng chung cho handler
    views.py              # /id /start /join /sodu /baocao + job sao lưu
    chi.py                # /chi + Đổi ngày + Xoá
    tra.py                # /tra
    main.py               # lắp ráp Application
```

---

### Task 1: Khung dự án, cấu hình, model, tiền & ngày

**Files:**
- Create: `tien-nha-bot/requirements.txt`, `.env.example`, `.gitignore`, `bot/__init__.py` (rỗng), `bot/config.py`, `bot/models.py`, `bot/money.py`, `bot/dates.py`

**Interfaces:**
- Produces:
  - `config.Config` (frozen dataclass): `bot_token: str`, `gemini_api_key: str`, `group_id: int` (0 = chưa đặt), `admin_id: int` (0 = chưa đặt), `gemini_model: str` (mặc định `"gemini-flash-latest"`), `data_dir: Path` (mặc định `tien-nha-bot/data`, ghi đè bằng `DATA_DIR`).
  - `config.load_config() -> Config` — `load_dotenv()`; thiếu `BOT_TOKEN` → `SystemExit("Thiếu BOT_TOKEN trong .env")`; tạo `data_dir/photos` nếu chưa có.
  - `models.CATEGORIES: list[str]`, `models.Member(user_id: int, name: str, username: str | None)` (frozen; username chữ thường, không `@`), `models.Entry` (dataclass): `id: int, kind: str ("expense"|"payment"), month: str ("YYYY-MM"), day: date, payer_id: int, recipient_id: int | None, category: str | None, amount: int, participants: list[int], photo_path: str | None, created_by: int, message_id: int | None, deleted: bool`.
  - `money.parse_amount(text: str) -> int | None`, `money.fmt_money(n: int, signed: bool = False) -> str`, `money.fmt_full(n: int) -> str`.
  - `dates.VN`, `dates.today_vn() -> date`, `dates.month_of(d: date) -> str`, `dates.month_label(month: str) -> str`, `dates.parse_month(text: str | None, today: date) -> str | None`, `dates.parse_day(text: str, today: date) -> date | None`.

- [ ] **Step 1: Tạo `requirements.txt`, `.env.example`, `.gitignore`, `bot/__init__.py`, `config.py`, `models.py`** theo Interfaces.

- [ ] **Step 2: `money.py`** — hành vi bắt buộc:

| Hàm | Vào | Ra |
|---|---|---|
| `parse_amount` | `"500000"`, `"500.000"`, `"500,000"`, `" 500k "`, `"500K"` | `500000` |
| | `"1tr"` / `"1tr2"` / `"1tr25"` / `"1.5tr"` / `"1,5tr"` | `1000000` / `1200000` / `1250000` / `1500000` / `1500000` |
| | `"1.5k"` | `1500` |
| | `"0"`, `"-5k"`, `"abc"`, `""`, `"5k5k"` | `None` |
| `fmt_money` | `500000` / `1200000` / `33333` / `0` | `"500k"` / `"1.200k"` / `"33.333đ"` / `"0"` |
| `fmt_money(signed=True)` | `400000` / `-100000` | `"+400k"` / `"−100k"` (dấu trừ U+2212) |
| `fmt_full` | `500000` | `"500.000đ"` |

Chữ số sau `tr` là phần lẻ của triệu (`1tr2` = 1,2 triệu). Không có hậu tố thì bỏ mọi `.`/`,` rồi đọc số nguyên.

- [ ] **Step 3: `dates.py`** — hành vi bắt buộc (với `today = date(2026, 12, 2)` trừ khi ghi khác):

| Hàm | Vào | Ra |
|---|---|---|
| `month_of` | `date(2026,11,30)` | `"2026-11"` |
| `month_label` | `"2026-11"` | `"11-2026"` |
| `parse_month` | `None` / `""` | `"2026-12"` |
| | `"11"` / `"12"` | `"2026-11"` / `"2026-12"` |
| | `"11"` với `today=date(2027,1,5)` | `"2026-11"` (tháng 11 gần nhất không ở tương lai) |
| | `"11-2026"` / `"11/2026"` / `"1-2027"` | `"2026-11"` / `"2026-11"` / `None` (tương lai) |
| | `"13"`, `"abc"` | `None` |
| `parse_day` | `"30/11"` / `"30/11/2026"` | `date(2026,11,30)` |
| | `"30/12"` với `today=date(2027,1,2)` | `date(2026,12,30)` |
| | `"05/12"` (tương lai), `"31/02"`, `"abc"` | `None` |

`today_vn()` = `datetime.now(VN).date()`.

- [ ] **Step 4: Commit** — `git add tien-nha-bot && git commit -m "feat(bot): scaffold config, models, money and date parsing"`

---

### Task 2: Cơ sở dữ liệu SQLite

**Files:**
- Create: `tien-nha-bot/bot/db.py`

**Interfaces:**
- Consumes: `models.Member`, `models.Entry`, `dates.month_of`.
- Produces: `class Db`:
  - `__init__(self, path: Path) -> None` — mở kết nối, `PRAGMA foreign_keys=ON`, tạo bảng nếu chưa có.
  - `upsert_member(user_id: int, name: str, username: str | None) -> None`
  - `member(user_id: int) -> Member | None`; `member_by_username(username: str) -> Member | None` (không phân biệt hoa thường, bỏ `@` đầu); `members() -> list[Member]` (theo thứ tự join)
  - `add_expense(payer_id: int, created_by: int, amount: int, category: str, day: date, participants: list[int], photo_path: str | None) -> Entry` — `month = month_of(day)`; ghi entry + participants trong **một transaction**.
  - `add_payment(payer_id: int, recipient_id: int, created_by: int, amount: int, month: str, day: date) -> Entry`
  - `set_message_id(entry_id: int, message_id: int) -> None`
  - `entry(entry_id: int) -> Entry | None` (trả cả khoản đã xoá, `deleted=True`)
  - `change_day(entry_id: int, day: date) -> Entry` — khoản chi: cập nhật `day` **và** `month = month_of(day)`; trả nợ: không gọi (handler không cho).
  - `delete(entry_id: int) -> None` — `deleted_at = now(VN)`, không xoá cứng.
  - `month_entries(month: str) -> list[Entry]` — chưa xoá, sắp theo `(day, id)`.
  - `months() -> list[str]` — các tháng có khoản chưa xoá, mới nhất trước.
  - `backup_to(dest: Path) -> None` — dùng `sqlite3.Connection.backup` (bản chụp nhất quán khi bot đang chạy).

- [ ] **Step 1: Viết schema** (ba bảng):

```sql
CREATE TABLE IF NOT EXISTS members(
  user_id INTEGER PRIMARY KEY, name TEXT NOT NULL, username TEXT, joined_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS entries(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  kind TEXT NOT NULL CHECK(kind IN ('expense','payment')),
  month TEXT NOT NULL, day TEXT NOT NULL,
  payer_id INTEGER NOT NULL REFERENCES members(user_id),
  recipient_id INTEGER REFERENCES members(user_id),
  category TEXT, amount INTEGER NOT NULL CHECK(amount > 0), photo_path TEXT,
  created_by INTEGER NOT NULL, created_at TEXT NOT NULL, deleted_at TEXT, message_id INTEGER);
CREATE TABLE IF NOT EXISTS participants(
  entry_id INTEGER NOT NULL REFERENCES entries(id), user_id INTEGER NOT NULL REFERENCES members(user_id),
  PRIMARY KEY(entry_id, user_id));
```

- [ ] **Step 2: Cài đặt các phương thức** theo Interfaces. Một kết nối dùng chung (bot chạy một event loop). `upsert_member` giữ nguyên `joined_at` cũ khi cập nhật tên.

- [ ] **Step 3: Commit** — `git commit -m "feat(bot): add SQLite ledger storage"`

---

### Task 3: Tính sổ (hàm thuần)

**Files:**
- Create: `tien-nha-bot/bot/ledger.py`

**Interfaces:**
- Consumes: `models.Entry`.
- Produces:
  - `share_of(e: Entry) -> int` — `e.amount // len(e.participants)`.
  - `entry_deltas(e: Entry) -> dict[int, int]` — thay đổi số dư mỗi người do một dòng.
  - `balances(entries: list[Entry]) -> dict[int, int]` — tổng delta, bỏ dòng `deleted`; giữ cả người có số dư 0 nếu họ xuất hiện trong tháng.
  - `settle(bal: dict[int, int]) -> list[tuple[int, int, int]]` — `(người_trả, người_nhận, số_tiền)`.

- [ ] **Step 1: Cài đặt** — hành vi bắt buộc (H, L, M, T, A là user id):

| Dòng | `entry_deltas` |
|---|---|
| Chi 500.000, payer H, tham gia [H,L,M,T,A] | `{H:+400000, L:-100000, M:-100000, T:-100000, A:-100000}` |
| Chi 100.000, payer H, tham gia [H,L,M] | `{H:+66666, L:-33333, M:-33333}` (share 33.333, H nhận `share×3 − share`; tổng = 0) |
| Chi 300.000, payer H, tham gia [L,M,T] (mua hộ) | `{H:+300000, L:-100000, M:-100000, T:-100000}` |
| Trả nợ L → H 100.000 | `{L:+100000, H:-100000}` |

Quy tắc: payer `+share×n`, mỗi người tham gia `−share`; payer kiêm tham gia thì cộng dồn hai phần. Tổng mọi delta luôn = 0.

`settle`: lặp — lấy người âm nhiều nhất và người dương nhiều nhất (hoà thì `user_id` nhỏ hơn trước), chuyển `min(|âm|, dương)`, đến khi mọi số dư = 0. Ví dụ `{H:+300000, L:0, M:-100000, T:-100000, A:-100000}` → `[(M,H,100000),(T,H,100000),(A,H,100000)]` theo thứ tự `user_id` của M, T, A.

- [ ] **Step 2: Commit** — `git commit -m "feat(bot): add ledger balance and settlement math"`

---

### Task 4: Đọc tổng tiền từ ảnh (Gemini)

**Files:**
- Create: `tien-nha-bot/bot/ocr.py`

**Interfaces:**
- Produces: `async def read_total(image: bytes, api_key: str, model: str) -> int | None`

- [ ] **Step 1: Cài đặt** — `genai.Client(api_key=api_key).aio.models.generate_content(...)` với `types.Part.from_bytes(data=image, mime_type="image/jpeg")` + prompt, `GenerateContentConfig(response_mime_type="application/json")`. Prompt yêu cầu JSON `{"total": <số tiền phải trả cuối cùng, đồng, số nguyên> | null}` (null nếu không phải hoá đơn/không đọc được). Bọc `asyncio.wait_for(..., 30)`. **Mọi** exception, JSON hỏng, `total` không phải int dương → `logging.warning` + trả `None`. `api_key` rỗng → `None` ngay.

- [ ] **Step 2: Commit** — `git commit -m "feat(bot): read receipt totals with Gemini"`

---

### Task 5: Sinh file Excel tháng

**Files:**
- Create: `tien-nha-bot/bot/excel.py`

**Interfaces:**
- Consumes: `Entry`, `Member`, `CATEGORIES`, `ledger.entry_deltas/share_of/balances/settle`, `dates.month_label`, `money.fmt_money`.
- Produces: `build_month_report(month: str, entries: list[Entry], members: dict[int, Member], data_dir: Path, out_path: Path) -> None`

- [ ] **Step 1: Cài đặt** bằng `openpyxl`, một sheet tên `month_label(month)`:
  - Hàng 1 (in đậm, cố định khi cuộn): `Ngày | Người trả | Loại | Số tiền | Tham gia | Mỗi người | Ảnh |` + một cột mỗi thành viên có delta trong tháng (thứ tự theo `members`).
  - Mỗi `entry` (đã sắp sẵn): `dd/mm`; người trả (`"Lan → Huân"` với trả nợ); loại (`"Trả nợ"` với trả nợ); số tiền; tên người tham gia nối `", "`; `share_of`; ảnh; các ô delta (ô trống khi người đó không liên quan).
  - Ảnh: mở `data_dir / photo_path` bằng Pillow, thu về cao 80px, chèn `openpyxl.drawing.image.Image` neo ở ô cột Ảnh, đặt chiều cao hàng 62 (pt). File ảnh mất → để trống, không lỗi.
  - Sau một hàng trống: `Tổng chi theo loại` — mỗi loại trong `CATEGORIES` một dòng (chỉ khoản chi, không tính trả nợ) + dòng `Cả tháng`; rồi dòng `Số dư cuối tháng` với số dư dưới cột từng người; rồi dòng `Cần chuyển:` + chuỗi `"M → H 100k · …"` (hoặc `"Đã xong"` nếu rỗng).
  - Ô tiền dạng số với `number_format = "#,##0"`; độ rộng cột vừa chữ.

- [ ] **Step 2: Commit** — `git commit -m "feat(bot): generate monthly Excel report"`

---

### Task 6: Helper chung, lệnh xem, khung `main.py`

**Files:**
- Create: `tien-nha-bot/bot/common.py`, `bot/views.py`, `bot/main.py`

**Interfaces:**
- Consumes: mọi thứ ở Task 1–5. `cfg` và `db` đặt trong `context.bot_data["cfg"]`, `context.bot_data["db"]`.
- Produces (`common.py`):
  - Quy ước callback data: nút trong luồng `"{flow}:{owner_id}:{action}[:{arg}]"` với `flow ∈ {"chi","tra"}`; nút trên tin đã lưu `"e:date:{entry_id}"`, `"e:del:{entry_id}"`.
  - `async def require_member(update, context) -> Member | None` — chưa join → trả lời "Bạn chưa đăng ký, gõ /join trước" và trả `None`.
  - `async def resolve_payer(update, context) -> Member | None` — không đối số hoặc `me` → người gửi; entity `mention` `@abc` → `db.member_by_username`; entity `text_mention` → `db.member(entity.user.id)`; không tìm thấy/chưa join → trả lời "Không tìm thấy {x} trong danh sách, người đó cần gõ /join" và trả `None`.
  - `def can_modify(entry: Entry, user_id: int, admin_id: int) -> bool` — `user_id in {entry.created_by, entry.payer_id, admin_id}`.
  - `def render_entry(entry: Entry, members: dict[int, Member]) -> str` — chi: `"✅ {payer} trả {fmt_money(amount)} tiền {category.lower()} · {dd/mm}\n{tên tham gia, ", "} · mỗi người {fmt_money(share)}"`; trả nợ: `"💸 {payer} trả {recipient} {fmt_money(amount)} cho tháng {month_label} · {dd/mm}"`; nếu `created_by != payer_id` thêm dòng `"({creator} ghi hộ)"`; nếu `deleted` thay emoji đầu bằng `"🗑 Đã xoá: "`.
  - `def entry_keyboard(entry: Entry) -> InlineKeyboardMarkup | None` — chi: `[Đổi ngày] [Xoá]`; trả nợ: `[Xoá]`; đã xoá: `None`.
  - `async def owner_guard(update, context) -> None` — đăng ký ở group `-1` với pattern `^(chi|tra):`; `query.from_user.id != owner_id` → `query.answer("Chỉ {tên owner} thao tác được khoản này")` rồi `raise ApplicationHandlerStop`.
  - `async def stale_button(update, context) -> None` — đăng ký **cuối** group 0 với pattern `^(chi|tra):`; `query.answer("Luồng đã hết hạn, gõ lại lệnh")`.
- Produces (`views.py`): `cmd_id`, `cmd_start`, `cmd_join`, `cmd_sodu`, `cmd_baocao` (đều `async (update, context) -> None`), `async def job_backup(context) -> None`.
- Produces (`main.py`): `def main() -> None`; `group_filter(cfg) -> filters.BaseFilter` để Task 7/8 dùng.

- [ ] **Step 1: `common.py`** theo Interfaces.

- [ ] **Step 2: `views.py`:**
  - `/id` (mọi chat): `"chat_id={chat.id}\nuser_id={user.id}"` — để lấy `GROUP_ID`/`ADMIN_ID` lần đầu.
  - `/start` (chat riêng, chỉ `ADMIN_ID`): "Sao lưu hằng tuần sẽ gửi vào đây."
  - `/join`: `upsert_member(user.id, user.full_name, user.username.lower() if có)` → "Đã đăng ký {tên}".
  - `/sodu [tháng]`: `parse_month(args, today_vn())`, sai → "Không hiểu tháng, ví dụ: /sodu 11 hoặc /sodu 11-2026". Không có khoản → "Tháng {label} chưa có khoản nào". Có → đúng mẫu spec: dòng tiêu đề, dòng số dư (`fmt_money(signed=True)`, nối `" · "`), dòng `Cần chuyển:` từ `settle` (bỏ nếu rỗng). Chỉ khi xem tháng hiện tại: với mỗi tháng cũ hơn trong `db.months()` còn người âm → `"⚠ Tháng {label} chưa xong: {tên} {số âm}, … (gõ /sodu {label})"`.
  - `/baocao [tháng]`: parse như trên; không có khoản → câu như `/sodu`; có → `build_month_report` vào `tempfile.TemporaryDirectory()`, gửi `send_document` tên `"{label}.xlsx"`.
  - `job_backup`: `db.backup_to(tmp/"bot.db")`, gửi tới `ADMIN_ID` kèm caption ngày; lỗi gửi → `logging.exception`, không làm sập bot.

- [ ] **Step 3: `main.py`:** `logging.basicConfig(level=INFO)`; `load_config`; `Db(cfg.data_dir/"bot.db")`; `Application.builder().token(...).build()`; `bot_data` cfg/db. `group_filter(cfg)` = `filters.Chat(cfg.group_id)` (khi `group_id == 0`, trả filter không khớp gì → chỉ `/id` chạy). Đăng ký: group −1 `owner_guard`; group 0 theo thứ tự: `/id`, `/start` (`filters.ChatType.PRIVATE & filters.User(cfg.admin_id)`), `/join`, `/sodu`, `/baocao` (có `group_filter`), [chỗ cho Task 7, 8], `stale_button` cuối cùng. Nếu `admin_id`: `job_queue.run_daily(job_backup, time=time(21, 0, tzinfo=VN), days=(0,))` (PTB ≥20: 0 = Chủ nhật). `run_polling(allowed_updates=Update.ALL_TYPES)`. `if __name__ == "__main__": main()`.

- [ ] **Step 4: Commit** — `git commit -m "feat(bot): add join, balance and report commands"`

---

### Task 7: Luồng `/chi`, `Đổi ngày`, `Xoá`

**Files:**
- Create: `tien-nha-bot/bot/chi.py`
- Modify: `tien-nha-bot/bot/main.py` (đăng ký vào chỗ đã chừa)

**Interfaces:**
- Consumes: `common.*`, `ocr.read_total`, `money.parse_amount/fmt_full`, `dates.today_vn/parse_day`, `db.add_expense/set_message_id/entry/change_day/delete/members`.
- Produces: `def build_chi_handlers(grp: filters.BaseFilter) -> list[BaseHandler]` — trả theo thứ tự: ConversationHandler `/chi`, ConversationHandler `Đổi ngày`, CallbackQueryHandler `^e:del:`.

- [ ] **Step 1: ConversationHandler `/chi`** — `per_user=True, per_chat=True`, `conversation_timeout=600`, fallback `/huy` → "Đã huỷ". Trạng thái lưu trong `context.user_data["chi"]` (`payer_id`, `amount`, `photo_path`, `category`, `selected: set[int]`).
  1. Entry `CommandHandler("chi", ..., filters=grp)`: `require_member` → `resolve_payer` → "Gửi ảnh hoá đơn hoặc gõ số tiền" → `AMOUNT`.
  2. `AMOUNT`, ảnh: tải ảnh lớn nhất, lưu `data_dir/photos/{uuid4().hex}.jpg`, `photo_path` lưu đường dẫn tương đối `"photos/…"`; `read_total` → có số: `"Đọc được {fmt_full}"` + `[Đúng] [Sửa]` → `CONFIRM`; `None`: "Không đọc được số tiền, bạn gõ số giúp" → ở lại `AMOUNT` (ảnh giữ). Trong lúc đọc gửi `ChatAction.TYPING`.
  3. `AMOUNT`, chữ (không phải lệnh): `parse_amount` → `None`: "Không hiểu số tiền, ví dụ: 500k, 1tr2, 150000" → ở lại; có → hỏi loại → `CATEGORY`.
  4. `CONFIRM`: `Đúng` → hỏi loại → `CATEGORY`; `Sửa` → "Gõ số tiền" → `AMOUNT`.
  5. `CATEGORY`: nút theo `CATEGORIES` (callback mang chỉ số) → bàn phím người tham gia, **mặc định chọn hết** `db.members()`, nhãn `"✓ {tên}"`/`"{tên}"`, cuối là `[Xong]` → `PARTICIPANTS`.
  6. `PARTICIPANTS`: bấm tên → đảo chọn, sửa lại bàn phím; `Xong` với 0 người → `query.answer("Chọn ít nhất 1 người", show_alert=True)`; ngược lại `add_expense(..., day=today_vn())`, sửa tin thành `render_entry` + `entry_keyboard`, `set_message_id`, xoá `user_data["chi"]` → `END`.
  7. Timeout: gửi "⏱ Đã huỷ /chi vì quá 10 phút" (handler ở `ConversationHandler.TIMEOUT`).
- [ ] **Step 2: ConversationHandler `Đổi ngày`** — entry `CallbackQueryHandler("^e:date:")`: `entry` không có/đã xoá/không phải chi → `query.answer("Khoản này không đổi được")`; `can_modify` sai → `query.answer("Chỉ người ghi, người trả hoặc admin đổi được")`; đúng → "Gõ ngày mới (dd/mm)" → `WAIT_DAY` (`per_user`, `conversation_timeout=600`, `/huy`). `WAIT_DAY`: `parse_day` → `None`: "Ngày không hợp lệ hoặc ở tương lai, gõ lại (dd/mm)"; có → `change_day`, sửa tin gốc (`chat_id` nhóm + `message_id` của entry) bằng `render_entry` + `entry_keyboard`, trả lời "Đã đổi ngày" → `END`.
- [ ] **Step 3: `Xoá`** — `^e:del:`: kiểm tra như trên (`"Khoản này đã xoá"` nếu đã xoá); đúng → `db.delete`, sửa tin thành `render_entry` của bản đã xoá, bỏ bàn phím.
- [ ] **Step 4: Đăng ký trong `main.py`** — `for h in build_chi_handlers(group_filter(cfg)): app.add_handler(h)` trước `stale_button`.
- [ ] **Step 5: Commit** — `git commit -m "feat(bot): add /chi expense flow with change-date and delete"`

---

### Task 8: Luồng `/tra`

**Files:**
- Create: `tien-nha-bot/bot/tra.py`
- Modify: `tien-nha-bot/bot/main.py`

**Interfaces:**
- Consumes: `common.*`, `ledger.balances/settle`, `dates.parse_month/month_label/today_vn`, `money.parse_amount/fmt_full`, `db.add_payment/months/month_entries/members/set_message_id`. Nút `Xoá` của trả nợ dùng chung handler `^e:del:` của Task 7.
- Produces: `def build_tra_handler(grp: filters.BaseFilter) -> ConversationHandler`

- [ ] **Step 1: Cài đặt** — `per_user=True, per_chat=True`, `conversation_timeout=600` (TIMEOUT: "⏱ Đã huỷ /tra vì quá 10 phút"), fallback `/huy`. Trạng thái trong `context.user_data["tra"]`.
  1. Entry `CommandHandler("tra", ..., filters=grp)`: `require_member` → `resolve_payer` → "Trả cho ai?" + nút mọi thành viên trừ payer → `RECIPIENT`.
  2. `RECIPIENT` → "Cho tháng nào?" + nút `month_label` của các tháng trong `db.months()` mà payer có `balances(...)[payer] < 0` (mới nhất trước) + `[Tháng khác]` → `MONTH`.
  3. `MONTH`: nút tháng → bước số tiền; `Tháng khác` → "Gõ tháng (MM hoặc MM-YYYY)" → `MONTH_TEXT`; `parse_month` `None` → hỏi lại.
  4. Bước số tiền: "Số tiền?" + nếu `settle(balances(month_entries(month)))` có cặp `(payer, recipient, x)` thì nút `[{fmt_full(x)}]` → `AMOUNT`.
  5. `AMOUNT`: nút gợi ý hoặc chữ qua `parse_amount` (sai → hỏi lại) → `add_payment(payer, recipient, created_by=người gửi, amount, month, day=today_vn())` → gửi `render_entry` + `entry_keyboard` vào nhóm, `set_message_id` → `END`.
- [ ] **Step 2: Đăng ký trong `main.py`** trước `stale_button`.
- [ ] **Step 3: Commit** — `git commit -m "feat(bot): add /tra debt payment flow"`

---

### Task 9: Triển khai 24/7 và README

**Files:**
- Create: `tien-nha-bot/deploy/tien-nha-bot.service`, `tien-nha-bot/README.md`

- [ ] **Step 1: Unit systemd** — `WorkingDirectory=/opt/tien-nha-bot`, `ExecStart=/opt/tien-nha-bot/.venv/bin/python -m bot.main`, `Restart=always`, `RestartSec=5`, `User=tiennha`, `Environment=TZ=Asia/Ho_Chi_Minh`, `After=network-online.target`, `WantedBy=multi-user.target`.
- [ ] **Step 2: README** (tiếng Việt, từng bước cho người mới), các mục:
  1. Tạo bot: BotFather `/newbot`; `/setprivacy` → Disable; `/setcommands` với `join`, `chi`, `tra`, `sodu`, `baocao`, `huy` kèm mô tả ngắn.
  2. Lấy key Gemini tại Google AI Studio (aistudio.google.com/apikey).
  3. Chạy thử trên máy: venv, `pip install -r requirements.txt`, chép `.env.example` → `.env`, `python -m bot.main`; thêm bot vào nhóm, gõ `/id` trong nhóm (→ `GROUP_ID`) và chat riêng (→ `ADMIN_ID`), điền `.env`, chạy lại; admin nhắn `/start` cho bot.
  4. Lên máy chủ (VPS thuê hoặc Oracle Always Free, Ubuntu 24.04): `apt install python3-venv git`, tạo user `tiennha`, clone vào `/opt/tien-nha-bot`, venv + cài, `.env`, chép unit vào `/etc/systemd/system/`, `systemctl enable --now tien-nha-bot`, xem log `journalctl -u tien-nha-bot -f`.
  5. Cập nhật: `git pull` + `systemctl restart tien-nha-bot`.
  6. Khôi phục từ sao lưu: dừng service, chép `bot.db` nhận được vào `data/`, chạy lại.
  7. Danh sách thử tay trong nhóm thử (người dùng tự làm): mọi người `/join`; `/chi` bằng ảnh và bằng số; bỏ chọn một người; `/chi @abc`; người khác bấm nút của mình; `Đổi ngày` sang tháng trước; `Xoá`; `/tra` có nút gợi ý; `/sodu`, `/sodu 11`; `/baocao`; khởi động lại bot giữa luồng rồi bấm nút cũ.
  8. Lưu ý: ảnh không có trong bản sao lưu; gói miễn phí Gemini có giới hạn lượt.
- [ ] **Step 3: Commit** — `git commit -m "docs(bot): add deployment unit and setup guide"`
