import logging
import tempfile
from pathlib import Path

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import TelegramError

from .common import Ctx, deps, render_entry, require_member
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
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / f"{label}.xlsx"
        build_month_report(month, entries, {m.user_id: m for m in db.members()}, cfg.data_dir, out)
        data = out.read_bytes()
    await update.effective_message.reply_document(data, filename=f"{label}.xlsx")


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
    await update.effective_message.reply_text(
        f"Xoá hết {count} khoản (chi + trả nợ) của tháng {label}?",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("🗑 Xoá hết", callback_data=f"adm:clear:{month}"),
            InlineKeyboardButton("Huỷ", callback_data="adm:cancel"),
        ]]),
    )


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
    month = query.data.split(":")[2]
    entries = db.month_entries(month)
    members = {m.user_id: m for m in db.members()}
    for e in entries:
        db.delete(e.id)  # xoá mềm như nút Xoá: không còn tính vào /sodu, /baocao
        if e.message_id:
            try:
                await context.bot.edit_message_text(render_entry(db.entry(e.id), members),
                                                    chat_id=cfg.group_id, message_id=e.message_id)
            except TelegramError:
                pass  # tin trong nhóm đã bị xoá tay hoặc quá cũ: bỏ qua, sổ vẫn đã xoá
    await query.edit_message_text(f"Đã xoá {len(entries)} khoản của tháng {month_label(month)}.")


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
