import logging

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, MessageEntity, Update
from telegram.constants import ChatType
from telegram.error import TelegramError
from telegram.ext import ApplicationHandlerStop, ContextTypes, ConversationHandler

from .config import Config
from .dates import month_label
from .db import Db
from .ledger import share_of
from .models import Entry, Member
from .money import fmt_money

log = logging.getLogger(__name__)
Ctx = ContextTypes.DEFAULT_TYPE

# Callback data: nút trong luồng "{flow}:{owner_id}:{action}"; nút trên tin đã lưu "e:date:{id}", "e:del:{id}".
FLOW_BUTTON = r"^(chi|tra):"
JUMP_TTL = 30  # giây giữ nút "Mở chat với bot" trong nhóm
TG_PHOTO = "tg:"  # photo_path dạng "tg:<file_id>": ảnh nằm trên Telegram, không lưu trên ổ đĩa


def deps(context: Ctx) -> tuple[Config, Db]:
    return context.bot_data["cfg"], context.bot_data["db"]


def flow_keyboard(flow: str, owner: int, rows: list[list[tuple[str, str]]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(text, callback_data=f"{flow}:{owner}:{action}") for text, action in row]
         for row in rows]
    )


def flow_action(data: str) -> str:
    return data.split(":", 2)[2]


async def require_member(update: Update, context: Ctx) -> Member | None:
    _, db = deps(context)
    member = db.member(update.effective_user.id)
    if not member:
        await update.effective_message.reply_text("Bạn chưa đăng ký, gõ /join trước")
    return member


async def resolve_payer(update: Update, context: Ctx) -> Member | None:
    """Người trả: mặc định/'me' là người gõ lệnh; '@abc' hoặc mention chọn từ gợi ý là người được ghi hộ.

    Mở từ nút "Ghi trong chat riêng" (/start chi hoặc /start chi_<id>): lấy người trả từ link."""
    _, db = deps(context)
    msg = update.effective_message
    if msg.text.startswith("/start"):
        _, _, uid = context.args[0].partition("_")
        member = db.member(int(uid)) if uid else db.member(update.effective_user.id)
        if not member:
            await msg.reply_text("Không tìm thấy người trả trong danh sách, người đó cần gõ /join trong nhóm")
        return member
    if not context.args or context.args[0].lower() == "me":
        return db.member(update.effective_user.id)
    member = None
    for ent in msg.entities:
        if ent.type == MessageEntity.TEXT_MENTION:
            member = db.member(ent.user.id)
            break
        if ent.type == MessageEntity.MENTION:
            member = db.member_by_username(msg.parse_entity(ent))
            break
    if not member:
        await msg.reply_text(f"Không tìm thấy {' '.join(context.args)} trong danh sách, người đó cần gõ /join")
    return member


def can_modify(entry: Entry, user_id: int, admin_id: int) -> bool:
    return user_id in {entry.created_by, entry.payer_id, admin_id}


def render_entry(e: Entry, members: dict[int, Member]) -> str:
    def name(uid: int) -> str:
        return members[uid].name if uid in members else str(uid)

    if e.kind == "expense":
        icon = "✅"
        text = (f"{name(e.payer_id)} trả {fmt_money(e.amount)} tiền {e.category.lower()} · {e.day:%d/%m}\n"
                f"{', '.join(name(uid) for uid in e.participants)} · mỗi người {fmt_money(share_of(e))}")
    else:
        icon = "💸"
        text = (f"{name(e.payer_id)} trả {name(e.recipient_id)} {fmt_money(e.amount)} "
                f"cho tháng {month_label(e.month)} · {e.day:%d/%m}")
    if e.created_by != e.payer_id:
        text += f"\n({name(e.created_by)} ghi hộ)"
    return f"🗑 Đã xoá: {text}" if e.deleted else f"{icon} {text}"


def entry_keyboard(e: Entry) -> InlineKeyboardMarkup | None:
    if e.deleted:
        return None
    buttons = [InlineKeyboardButton("Xoá", callback_data=f"e:del:{e.id}")]
    if e.kind == "expense":
        buttons.insert(0, InlineKeyboardButton("Đổi ngày", callback_data=f"e:date:{e.id}"))
    return InlineKeyboardMarkup([buttons])


def one_line(entry: Entry, members: dict[int, Member]) -> str:
    return f"#{entry.id} " + render_entry(entry, members).replace("\n", " · ")


async def delete_entry(context: Ctx, entry_id: int, actor_id: int) -> Entry:
    """Xoá mềm một khoản (không còn tính vào /sodu, /baocao), ghi nhật ký, sửa tin kết quả trong nhóm thành "Đã xoá"."""
    cfg, db = deps(context)
    members = {m.user_id: m for m in db.members()}
    db.log(actor_id, "xoá", one_line(db.entry(entry_id), members))
    db.delete(entry_id)
    entry = db.entry(entry_id)
    if entry.message_id:
        try:
            await context.bot.edit_message_text(render_entry(entry, members),
                                                chat_id=cfg.group_id, message_id=entry.message_id)
        except TelegramError:
            pass  # tin trong nhóm đã bị xoá tay hoặc không sửa được: sổ vẫn đã xoá
    return entry


async def group_url(context: Ctx, message_id: int | None = None) -> str | None:
    """Link mở nhóm (tới đúng tin nếu có). Supergroup: link t.me/c; nhóm thường: link mời (bot phải là admin)."""
    cfg, _ = deps(context)
    gid = str(cfg.group_id)
    if gid.startswith("-100"):
        return f"https://t.me/c/{gid[4:]}" + (f"/{message_id}" if message_id else "")
    if "group_invite" not in context.bot_data:
        try:
            context.bot_data["group_invite"] = await context.bot.export_chat_invite_link(cfg.group_id)
        except TelegramError:
            log.info("Không lấy được link nhóm (bot chưa là admin của nhóm thường)")
            return None
    return context.bot_data["group_invite"]


async def back_to_group(context: Ctx, message_id: int | None = None) -> InlineKeyboardMarkup | None:
    url = await group_url(context, message_id)
    return InlineKeyboardMarkup([[InlineKeyboardButton("↩️ Về nhóm", url=url)]]) if url else None


async def post_entry(context: Ctx, entry: Entry, confirm) -> None:
    """Đăng kết quả vào nhóm (kèm nút Đổi ngày/Xoá), rồi báo lại trong chat riêng bằng
    `confirm(text, reply_markup=)` kèm nút "Về nhóm".

    Sổ đã ghi rồi nên lỗi gửi chỉ log, không để luồng kẹt rồi bấm lại ghi trùng."""
    cfg, db = deps(context)
    members = {m.user_id: m for m in db.members()}
    text = render_entry(entry, members)
    db.log(entry.created_by, "ghi", one_line(entry, members))
    message_id = None
    try:
        msg = await context.bot.send_message(cfg.group_id, text, reply_markup=entry_keyboard(entry))
        message_id = msg.message_id
        db.set_message_id(entry.id, message_id)
        note = "Đã gửi vào nhóm."
    except TelegramError:
        log.exception("Không đăng được tin cho khoản %s", entry.id)
        note = "⚠ Đã lưu nhưng chưa gửi được vào nhóm (xem bằng /sodu)."
    try:
        await confirm(f"{text}\n\n{note}", reply_markup=await back_to_group(context, message_id))
    except TelegramError:
        log.exception("Không báo được trong chat riêng cho khoản %s", entry.id)


async def open_private(update: Update, context: Ctx, flow: str, payer: Member, text: str,
                       reply_markup: InlineKeyboardMarkup | None = None) -> bool:
    """Gửi câu hỏi đầu tiên của luồng vào chat riêng của người gõ lệnh.

    Gõ trong nhóm: bot nhắn riêng luôn và xoá tin lệnh trong nhóm (nếu bot có quyền xoá).
    Người chưa bấm Start với bot (bot không nhắn riêng được): trả nút mở chat riêng, trả False."""
    msg = update.effective_message
    if update.effective_chat.type == ChatType.PRIVATE:
        await msg.reply_text(text, reply_markup=reply_markup)
        return True
    try:
        await context.bot.send_message(update.effective_user.id, text, reply_markup=reply_markup)
    except TelegramError:
        payload = flow if payer.user_id == update.effective_user.id else f"{flow}_{payer.user_id}"
        url = f"https://t.me/{context.bot.username}?start={payload}"
        await msg.reply_text(
            "Bot chưa nhắn riêng được cho bạn. Bấm nút rồi bấm Start (chỉ cần làm một lần).",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Ghi trong chat riêng", url=url)]]),
        )
        return False
    # Telegram không cho bot tự chuyển màn hình: để một nút mở chat riêng, tự xoá sau JUMP_TTL giây.
    try:
        jump = await msg.reply_text(
            "Đã nhắn riêng cho bạn 👇",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton(
                "👉 Mở chat với bot", url=f"https://t.me/{context.bot.username}")]]),
        )
        context.job_queue.run_once(_delete_message, JUMP_TTL, data=(jump.chat_id, jump.message_id))
    except TelegramError:
        log.warning("Không gửi được nút mở chat riêng")
    try:
        await msg.delete()
    except TelegramError:
        pass  # bot không có quyền xoá tin trong nhóm: để nguyên
    return True


async def _delete_message(context: Ctx) -> None:
    chat_id, message_id = context.job.data
    try:
        await context.bot.delete_message(chat_id, message_id)
    except TelegramError:
        pass  # tin đã bị xoá tay hoặc quá hạn xoá: bỏ qua


async def owner_guard(update: Update, context: Ctx) -> None:
    """Chặn người khác bấm nút trong luồng của người mở lệnh (đăng ký ở group -1)."""
    query = update.callback_query
    owner = int(query.data.split(":")[1])
    if query.from_user.id != owner:
        _, db = deps(context)
        member = db.member(owner)
        await query.answer(f"Chỉ {member.name if member else 'người mở lệnh'} thao tác được khoản này")
        raise ApplicationHandlerStop


async def stale_button(update: Update, context: Ctx) -> None:
    """Nút của luồng không còn sống (hết giờ, bot khởi động lại)."""
    await update.callback_query.answer("Luồng đã hết hạn, gõ lại lệnh")


def end_flow(key: str, text: str):
    """Handler kết thúc luồng (/huy hoặc hết giờ): xoá trạng thái của luồng và báo trong chat riêng."""
    async def handler(update: Update, context: Ctx) -> int:
        context.user_data.pop(key, None)
        try:
            await context.bot.send_message(update.effective_user.id, text)
        except TelegramError:
            log.warning("Không báo được việc kết thúc luồng %s", key)
        return ConversationHandler.END
    return handler
