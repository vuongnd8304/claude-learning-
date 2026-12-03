from telegram import Update
from telegram.constants import ChatAction, ChatType
from telegram.error import TelegramError
from telegram.ext import (BaseHandler, CallbackQueryHandler, CommandHandler, ConversationHandler,
                          MessageHandler, TypeHandler, filters)

from .common import (TG_PHOTO, Ctx, back_to_group, can_modify, delete_entry, deps, end_flow, entry_keyboard, flow_action,
                     flow_keyboard, one_line, open_private, post_entry, render_entry, require_member, resolve_payer)
from .dates import parse_day, today_vn
from .models import CATEGORIES, Member
from .money import fmt_full, parse_amount
from .ocr import read_total
from .quick import CATEGORY_HELP, QuickChi, parse_quick

AMOUNT, CONFIRM, CATEGORY, PARTICIPANTS = range(4)
WAIT_DAY = 0
END = ConversationHandler.END
TEXT = filters.TEXT & ~filters.COMMAND


def _category_keyboard(owner: int):
    buttons = [(cat, f"cat:{i}") for i, cat in enumerate(CATEGORIES)]
    return flow_keyboard("chi", owner, [buttons[:3], buttons[3:]])


def _people_keyboard(owner: int, members: list[Member], selected: set[int]):
    buttons = [(f"✓ {m.name}" if m.user_id in selected else m.name, f"tog:{m.user_id}") for m in members]
    rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
    return flow_keyboard("chi", owner, rows + [[("Xong", "done")]])


async def start(update: Update, context: Ctx) -> int:
    if not await require_member(update, context):
        return END
    _, db = deps(context)
    quick = parse_quick(update.effective_message, db, update.effective_user.id)
    if isinstance(quick, str):
        await update.effective_message.reply_text(
            f"{quick}\nMẫu: /chi me 160k tienan @a @b  (bỏ @… là cả nhà; loại: {CATEGORY_HELP})")
        return END
    if quick:
        await _save_quick(update, context, quick)
        return END
    payer = await resolve_payer(update, context)
    if not payer:
        return END
    context.user_data["chi"] = {"payer_id": payer.user_id, "photo_path": None}
    if not await open_private(update, context, "chi", payer, "Gửi ảnh hoá đơn hoặc gõ số tiền"):
        context.user_data.pop("chi", None)
        return END
    return AMOUNT


async def _save_quick(update: Update, context: Ctx, quick: QuickChi) -> None:
    """Ghi nhanh một dòng: lưu luôn, kết quả vào nhóm, báo lại trong chat riêng."""
    _, db = deps(context)
    user, msg = update.effective_user, update.effective_message
    participants = quick.participants or [m.user_id for m in db.members()]
    context.user_data.pop("chi", None)
    entry = db.add_expense(quick.payer.user_id, user.id, quick.amount, quick.category, today_vn(),
                           participants, None)

    async def confirm(text: str, reply_markup=None) -> None:
        await context.bot.send_message(user.id, text, reply_markup=reply_markup)

    await post_entry(context, entry, confirm if update.effective_chat.type != ChatType.PRIVATE else msg.reply_text)
    if update.effective_chat.type != ChatType.PRIVATE:
        try:
            await msg.delete()  # nhóm chỉ giữ tin kết quả (cần quyền xoá tin)
        except TelegramError:
            pass


async def on_photo(update: Update, context: Ctx) -> int:
    cfg, _ = deps(context)
    msg = update.effective_message
    state = context.user_data["chi"]
    await msg.chat.send_action(ChatAction.TYPING)
    image = bytes(await (await msg.photo[-1].get_file()).download_as_bytearray())
    # Ảnh để Telegram giữ hộ (chỉ lưu mã file_id): chạy trên Render ổ đĩa bị xoá mỗi lần khởi động lại.
    state["photo_path"] = TG_PHOTO + msg.photo[-1].file_id
    total = await read_total(image, cfg.gemini_api_key, cfg.gemini_model)
    if total is None:
        await msg.reply_text("Không đọc được số tiền, bạn gõ số giúp")
        return AMOUNT
    state["amount"] = total
    await msg.reply_text(
        f"Đọc được {fmt_full(total)}",
        reply_markup=flow_keyboard("chi", update.effective_user.id, [[("Đúng", "ok"), ("Sửa", "edit")]]),
    )
    return CONFIRM


async def on_text(update: Update, context: Ctx) -> int:
    msg = update.effective_message
    amount = parse_amount(msg.text)
    if amount is None:
        await msg.reply_text("Không hiểu số tiền, ví dụ: 500k, 1tr2, 150000")
        return AMOUNT
    context.user_data["chi"]["amount"] = amount
    await msg.reply_text(f"Số tiền: {fmt_full(amount)}\nLoại?",
                         reply_markup=_category_keyboard(update.effective_user.id))
    return CATEGORY


async def on_confirm(update: Update, context: Ctx) -> int:
    query = update.callback_query
    await query.answer()
    if flow_action(query.data) == "edit":
        await query.edit_message_text("Gõ số tiền")
        return AMOUNT
    amount = context.user_data["chi"]["amount"]
    await query.edit_message_text(f"Số tiền: {fmt_full(amount)}\nLoại?",
                                  reply_markup=_category_keyboard(query.from_user.id))
    return CATEGORY


async def on_category(update: Update, context: Ctx) -> int:
    query = update.callback_query
    await query.answer()
    _, db = deps(context)
    state = context.user_data["chi"]
    state["category"] = CATEGORIES[int(flow_action(query.data).split(":")[1])]
    members = db.members()
    state["selected"] = {m.user_id for m in members}  # mặc định chọn hết
    await query.edit_message_text(
        f"{fmt_full(state['amount'])} · {state['category']}\nAi tham gia?",
        reply_markup=_people_keyboard(query.from_user.id, members, state["selected"]),
    )
    return PARTICIPANTS


async def on_participant(update: Update, context: Ctx) -> int:
    query = update.callback_query
    _, db = deps(context)
    state = context.user_data["chi"]
    action = flow_action(query.data)
    members = db.members()
    if action != "done":
        state["selected"] ^= {int(action.split(":")[1])}
        await query.answer()
        await query.edit_message_reply_markup(_people_keyboard(query.from_user.id, members, state["selected"]))
        return PARTICIPANTS
    if not state["selected"]:
        await query.answer("Chọn ít nhất 1 người", show_alert=True)
        return PARTICIPANTS
    await query.answer()
    del context.user_data["chi"]  # bỏ trạng thái trước khi ghi: gửi tin lỗi cũng không bấm Xong lại được
    entry = db.add_expense(
        state["payer_id"], query.from_user.id, state["amount"], state["category"], today_vn(),
        [m.user_id for m in members if m.user_id in state["selected"]], state["photo_path"],
    )
    await post_entry(context, entry, query.edit_message_text)
    return END


async def date_start(update: Update, context: Ctx) -> int:
    query = update.callback_query
    cfg, db = deps(context)
    entry = db.entry(int(query.data.split(":")[2]))
    if not entry or entry.deleted or entry.kind != "expense":
        await query.answer("Khoản này không đổi được")
        return END
    if not can_modify(entry, query.from_user.id, cfg.admin_id):
        await query.answer("Chỉ người ghi, người trả hoặc admin đổi được")
        return END
    # Hỏi ngày mới trong chat riêng để nhóm chỉ thấy kết quả.
    text = render_entry(entry, {m.user_id: m for m in db.members()})
    try:
        await context.bot.send_message(query.from_user.id, f"{text}\n\nGõ ngày mới (dd/mm), /huy để bỏ")
    except TelegramError:
        await query.answer("Mở chat riêng với bot, bấm Start, rồi bấm lại Đổi ngày", show_alert=True)
        return END
    await query.answer("Bot đã nhắn riêng cho bạn")
    context.user_data["date_entry"] = entry.id
    return WAIT_DAY


async def date_text(update: Update, context: Ctx) -> int:
    msg = update.effective_message
    day = parse_day(msg.text, today_vn())
    if not day:
        await msg.reply_text("Ngày không hợp lệ hoặc ở tương lai, gõ lại (dd/mm)")
        return WAIT_DAY
    cfg, db = deps(context)
    entry_id = context.user_data.pop("date_entry")
    old_day = db.entry(entry_id).day
    entry = db.change_day(entry_id, day)
    members = {m.user_id: m for m in db.members()}
    db.log(update.effective_user.id, "đổi ngày", f"{old_day:%d/%m} → {day:%d/%m} · {one_line(entry, members)}")
    text = render_entry(entry, members)
    try:
        await context.bot.edit_message_text(
            text, chat_id=cfg.group_id, message_id=entry.message_id, reply_markup=entry_keyboard(entry),
        )
    except TelegramError:
        pass  # sổ đã cập nhật; tin cũ không sửa được (cùng ngày cũ, mất message_id, lỗi mạng) thì bỏ qua
    await msg.reply_text(f"{text}\n\nĐã đổi ngày, tin trong nhóm đã cập nhật.",
                         reply_markup=await back_to_group(context, entry.message_id))
    return END


async def on_delete(update: Update, context: Ctx) -> None:
    query = update.callback_query
    cfg, db = deps(context)
    entry = db.entry(int(query.data.split(":")[2]))
    if not entry or entry.deleted:
        await query.answer("Khoản này đã xoá")
        return
    if not can_modify(entry, query.from_user.id, cfg.admin_id):
        await query.answer("Chỉ người ghi, người trả hoặc admin xoá được")
        return
    await query.answer()
    await delete_entry(context, entry.id, query.from_user.id)


def build_chi_handlers(grp: filters.BaseFilter) -> list[BaseHandler]:
    private = filters.ChatType.PRIVATE
    return [
        # Gõ /chi trong nhóm hay chat riêng đều bắt đầu luồng; các bước diễn ra trong chat riêng
        # (per_chat=False: theo dõi theo người, không theo chat), kết quả gửi lại nhóm.
        ConversationHandler(
            entry_points=[CommandHandler("chi", start, grp | private),
                          CommandHandler("start", start, private & filters.Regex(r"^/start chi(_\d+)?$"))],
            states={
                AMOUNT: [MessageHandler(filters.PHOTO & private, on_photo), MessageHandler(TEXT & private, on_text)],
                CONFIRM: [CallbackQueryHandler(on_confirm, pattern=r"^chi:\d+:(ok|edit)$"),
                          MessageHandler(TEXT & private, on_text)],
                CATEGORY: [CallbackQueryHandler(on_category, pattern=r"^chi:\d+:cat:\d+$")],
                PARTICIPANTS: [CallbackQueryHandler(on_participant, pattern=r"^chi:\d+:(tog:\d+|done)$")],
                ConversationHandler.TIMEOUT: [
                    TypeHandler(Update, end_flow("chi", "⏱ Đã huỷ /chi vì quá 10 phút")),
                ],
            },
            fallbacks=[CommandHandler("huy", end_flow("chi", "Đã huỷ /chi"), private)],
            per_chat=False,
            conversation_timeout=600,
            allow_reentry=True,  # gõ lại lệnh giữa chừng thì bắt đầu lại, không im lặng
        ),
        ConversationHandler(
            entry_points=[CallbackQueryHandler(date_start, pattern=r"^e:date:\d+$")],
            states={WAIT_DAY: [MessageHandler(TEXT & private, date_text)]},
            fallbacks=[CommandHandler("huy", end_flow("date_entry", "Đã huỷ đổi ngày"), private)],
            per_chat=False,  # bấm nút trong nhóm, gõ ngày trong chat riêng: theo dõi theo người
            conversation_timeout=600,
            allow_reentry=True,  # bấm lại Đổi ngày khi đang chờ thì bắt đầu lại, không im lặng
        ),
        CallbackQueryHandler(on_delete, pattern=r"^e:del:\d+$"),
    ]
