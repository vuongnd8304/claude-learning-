import logging

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, MessageEntity, Update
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


async def post_entry(context: Ctx, entry: Entry, confirm) -> None:
    """Đăng kết quả vào nhóm (kèm nút Đổi ngày/Xoá), rồi báo lại trong chat riêng bằng `confirm(text)`.

    Sổ đã ghi rồi nên lỗi gửi chỉ log, không để luồng kẹt rồi bấm lại ghi trùng."""
    cfg, db = deps(context)
    text = render_entry(entry, {m.user_id: m for m in db.members()})
    try:
        msg = await context.bot.send_message(cfg.group_id, text, reply_markup=entry_keyboard(entry))
        db.set_message_id(entry.id, msg.message_id)
        note = "Đã gửi vào nhóm."
    except TelegramError:
        log.exception("Không đăng được tin cho khoản %s", entry.id)
        note = "⚠ Đã lưu nhưng chưa gửi được vào nhóm (xem bằng /sodu)."
    try:
        await confirm(f"{text}\n\n{note}")
    except TelegramError:
        log.exception("Không báo được trong chat riêng cho khoản %s", entry.id)


def private_redirect(flow: str):
    """/chi, /tra gõ trong nhóm: trả nút mở chat riêng với bot để làm các bước ở đó."""
    async def handler(update: Update, context: Ctx) -> None:
        if not await require_member(update, context):
            return
        payer = await resolve_payer(update, context)
        if not payer:
            return
        payload = flow if payer.user_id == update.effective_user.id else f"{flow}_{payer.user_id}"
        url = f"https://t.me/{context.bot.username}?start={payload}"
        await update.effective_message.reply_text(
            "Bấm nút để ghi trong chat riêng với bot, kết quả sẽ gửi lại vào nhóm.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Ghi trong chat riêng", url=url)]]),
        )
    return handler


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
    """Handler kết thúc luồng (/huy hoặc hết giờ): xoá trạng thái của luồng và báo."""
    async def handler(update: Update, context: Ctx) -> int:
        context.user_data.pop(key, None)
        await update.effective_message.reply_text(text)
        return ConversationHandler.END
    return handler
