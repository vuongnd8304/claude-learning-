import logging
import tempfile
from pathlib import Path

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatType

from .common import TG_PHOTO, Ctx, delete_entry, deps, require_member
from .dates import month_label, month_of, parse_month, today_vn
from .excel import build_month_report
from .ledger import balances, settle
from .money import fmt_money

log = logging.getLogger(__name__)


async def cmd_id(update: Update, context: Ctx) -> None:
    await update.effective_message.reply_text(
        f"chat_id={update.effective_chat.id}\nuser_id={update.effective_user.id}"
    )


async def cmd_start(update: Update, context: Ctx) -> None:
    cfg, _ = deps(context)
    lines = ["Đã kết nối với bot. Ghi chi tiêu ngay tại đây: /chi, /tra, /sodu, /baocao.",
             "Kết quả sẽ được gửi vào nhóm. Nếu chưa đăng ký, gõ /join trong nhóm trước."]
    if update.effective_user.id == cfg.admin_id:
        lines.append("Bạn là admin: file sao lưu hằng tuần sẽ gửi vào đây.")
    await update.effective_message.reply_text("\n".join(lines))


async def cmd_join(update: Update, context: Ctx) -> None:
    _, db = deps(context)
    user = update.effective_user
    db.upsert_member(user.id, user.full_name, user.username.lower() if user.username else None)
    db.log(user.id, "join", f"{user.full_name} (@{user.username})" if user.username else user.full_name)
    await update.effective_message.reply_text(f"Đã đăng ký {user.full_name}")


async def _month_arg(update: Update, context: Ctx, command: str) -> str | None:
    month = parse_month(" ".join(context.args or []), today_vn())
    if not month:
        await update.effective_message.reply_text(
            f"Không hiểu tháng, ví dụ: /{command} 11 hoặc /{command} 11-2026"
        )
    return month


async def cmd_sodu(update: Update, context: Ctx) -> None:
    if not await require_member(update, context):
        return
    month = await _month_arg(update, context, "sodu")
    if not month:
        return
    _, db = deps(context)
    members = {m.user_id: m for m in db.members()}
    bal = balances(db.month_entries(month))
    if not bal:
        lines = [f"Tháng {month_label(month)} chưa có khoản nào"]
    else:
        lines = [
            f"Số dư tháng {month_label(month)}",
            " · ".join(f"{m.name} {fmt_money(bal[uid], signed=True)}" for uid, m in members.items() if uid in bal),
        ]
        if moves := settle(bal):
            lines.append("Cần chuyển: " + " · ".join(
                f"{members[a].name} → {members[b].name} {fmt_money(x)}" for a, b, x in moves
            ))
    if month == month_of(today_vn()):
        for old in db.months():
            if old >= month:
                continue
            owing = [(uid, b) for uid, b in balances(db.month_entries(old)).items() if b < 0]
            if owing:
                who = ", ".join(f"{members[uid].name} {fmt_money(b)}" for uid, b in owing)
                lines.append(f"⚠ Tháng {month_label(old)} chưa xong: {who}  (gõ /sodu {month_label(old)})")
    await update.effective_message.reply_text("\n".join(lines))


async def cmd_baocao(update: Update, context: Ctx) -> None:
    if not await require_member(update, context):
        return
    month = await _month_arg(update, context, "baocao")
    if not month:
        return
    cfg, db = deps(context)
    entries = db.month_entries(month)
    label = month_label(month)
    if not entries:
        await update.effective_message.reply_text(f"Tháng {label} chưa có khoản nào")
        return
    photos = await fetch_photos(context, entries)
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / f"{label}.xlsx"
        build_month_report(month, entries, {m.user_id: m for m in db.members()}, photos, out)
        data = out.read_bytes()
    await update.effective_message.reply_document(data, filename=f"{label}.xlsx")


async def fetch_photos(context: Ctx, entries) -> dict[int, bytes]:
    """Ảnh hoá đơn của các khoản: "tg:<file_id>" tải lại từ Telegram; đường dẫn cũ đọc từ data_dir."""
    cfg, _ = deps(context)
    photos: dict[int, bytes] = {}
    for e in entries:
        if not e.photo_path:
            continue
        try:
            if e.photo_path.startswith(TG_PHOTO):
                tg_file = await context.bot.get_file(e.photo_path.removeprefix(TG_PHOTO))
                photos[e.id] = bytes(await tg_file.download_as_bytearray())
            elif (cfg.data_dir / e.photo_path).exists():
                photos[e.id] = (cfg.data_dir / e.photo_path).read_bytes()
        except Exception:
            log.warning("Không lấy được ảnh của khoản %s", e.id, exc_info=True)
    return photos


async def cmd_xoathang(update: Update, context: Ctx) -> None:
    """Admin: xoá hết các khoản của một tháng (vd. dữ liệu thử), có nút xác nhận."""
    cfg, db = deps(context)
    if update.effective_user.id != cfg.admin_id:
        await update.effective_message.reply_text("Chỉ admin dùng được lệnh này")
        return
    month = await _month_arg(update, context, "xoathang")
    if not month:
        return
    label, count = month_label(month), len(db.month_entries(month))
    if not count:
        await update.effective_message.reply_text(f"Tháng {label} chưa có khoản nào")
        return
    await update.effective_message.reply_text(*_confirm_clear(month, count))


def _confirm_clear(month: str, count: int) -> tuple[str, InlineKeyboardMarkup]:
    return (f"Xoá hết {count} khoản (chi + trả nợ) của tháng {month_label(month)}?",
            InlineKeyboardMarkup([[
                InlineKeyboardButton("🗑 Xoá hết", callback_data=f"adm:clear:{month}"),
                InlineKeyboardButton("Huỷ", callback_data="adm:cancel"),
            ]]))


async def on_admin_button(update: Update, context: Ctx) -> None:
    query = update.callback_query
    cfg, db = deps(context)
    if query.from_user.id != cfg.admin_id:
        await query.answer("Chỉ admin bấm được")
        return
    await query.answer()
    if query.data == "adm:cancel":
        await query.edit_message_text("Đã huỷ, không xoá gì.")
        return
    if query.data.startswith("adm:ask:"):  # nút "Xoá cả tháng" trong /xoa, /timkiem: hỏi lại trước khi xoá
        month = query.data.split(":")[2]
        text, markup = _confirm_clear(month, len(db.month_entries(month)))
        await query.edit_message_text(text, reply_markup=markup)
        return
    month = query.data.split(":")[2]
    entries = db.month_entries(month)
    db.log(query.from_user.id, "xoá tháng", f"{month_label(month)}: {len(entries)} khoản (chi tiết ở các dòng xoá sau)")
    for e in entries:
        await delete_entry(context, e.id, query.from_user.id)
    await query.edit_message_text(f"Đã xoá {len(entries)} khoản của tháng {month_label(month)}.")


async def cmd_nhatky(update: Update, context: Ctx) -> None:
    """Admin: xem nhật ký hoạt động. /nhatky [số dòng], mặc định 30."""
    cfg, db = deps(context)
    msg = update.effective_message
    if update.effective_user.id != cfg.admin_id:
        await msg.reply_text("Chỉ admin dùng được lệnh này")
        return
    if update.effective_chat.type != ChatType.PRIVATE:
        await msg.reply_text("Gõ /nhatky trong chat riêng với bot")
        return
    limit = min(int(context.args[0]), 500) if context.args and context.args[0].isdigit() else 30
    rows = db.logs(limit)
    if not rows:
        await msg.reply_text("Chưa có hoạt động nào")
        return
    members = {m.user_id: m.name for m in db.members()}
    chunk = f"📜 {len(rows)} hoạt động gần nhất (cũ → mới)"
    for at, uid, action, detail in rows:
        # at dạng ISO "2026-12-03T14:05:00+07:00"
        line = f"{at[8:10]}/{at[5:7]} {at[11:16]} · {members.get(uid, uid)} · {action} · {detail}"
        if len(chunk) + len(line) > 4000:  # giới hạn độ dài một tin Telegram
            await msg.reply_text(chunk)
            chunk = ""
        chunk += "\n" + line
    await msg.reply_text(chunk)


async def job_backup(context: Ctx) -> None:
    cfg, db = deps(context)
    today = today_vn()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bot.db"
            db.backup_to(path)
            data = path.read_bytes()
        await context.bot.send_document(
            cfg.admin_id, data, filename=f"bot-{today:%Y-%m-%d}.db", caption=f"Sao lưu {today:%d/%m/%Y}"
        )
    except Exception:
        log.exception("Sao lưu thất bại")
