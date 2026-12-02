from telegram import Update
from telegram.ext import (BaseHandler, CallbackQueryHandler, CommandHandler, ConversationHandler, MessageHandler,
                          TypeHandler, filters)

from .common import (Ctx, deps, end_flow, flow_action, flow_keyboard, open_private, post_entry,
                     require_member, resolve_payer)
from .dates import month_label, parse_month, today_vn
from .ledger import balances, settle
from .money import fmt_full, parse_amount

RECIPIENT, MONTH, MONTH_TEXT, AMOUNT = range(4)
END = ConversationHandler.END
TEXT = filters.TEXT & ~filters.COMMAND


async def start(update: Update, context: Ctx) -> int:
    if not await require_member(update, context):
        return END
    payer = await resolve_payer(update, context)
    if not payer:
        return END
    _, db = deps(context)
    others = [m for m in db.members() if m.user_id != payer.user_id]
    if not others:
        await update.effective_message.reply_text("Chưa có ai khác trong danh sách")
        return END
    context.user_data["tra"] = {"payer_id": payer.user_id}
    buttons = [(m.name, f"to:{m.user_id}") for m in others]
    keyboard = flow_keyboard("tra", update.effective_user.id, [buttons[i:i + 2] for i in range(0, len(buttons), 2)])
    if not await open_private(update, context, "tra", payer, f"{payer.name} trả cho ai?", keyboard):
        context.user_data.pop("tra", None)
        return END
    return RECIPIENT


async def on_recipient(update: Update, context: Ctx) -> int:
    query = update.callback_query
    await query.answer()
    _, db = deps(context)
    state = context.user_data["tra"]
    state["recipient_id"] = int(flow_action(query.data).split(":")[1])
    payer, recipient = db.member(state["payer_id"]), db.member(state["recipient_id"])
    # Chỉ gợi ý các tháng người trả còn âm, mới nhất trước.
    owing = [mo for mo in db.months() if balances(db.month_entries(mo)).get(payer.user_id, 0) < 0]
    rows = [[(month_label(mo), f"m:{mo}")] for mo in owing] + [[("Tháng khác", "other")]]
    await query.edit_message_text(f"{payer.name} trả {recipient.name} cho tháng nào?",
                                  reply_markup=flow_keyboard("tra", query.from_user.id, rows))
    return MONTH


async def on_month(update: Update, context: Ctx) -> int:
    query = update.callback_query
    await query.answer()
    action = flow_action(query.data)
    if action == "other":
        await query.edit_message_text("Gõ tháng (MM hoặc MM-YYYY)")
        return MONTH_TEXT
    return await _ask_amount(query.edit_message_text, context, query.from_user.id, action.split(":")[1])


async def on_month_text(update: Update, context: Ctx) -> int:
    msg = update.effective_message
    month = parse_month(msg.text, today_vn())
    if not month:
        await msg.reply_text("Không hiểu tháng, gõ lại (MM hoặc MM-YYYY)")
        return MONTH_TEXT
    return await _ask_amount(msg.reply_text, context, update.effective_user.id, month)


async def _ask_amount(send, context: Ctx, owner: int, month: str) -> int:
    _, db = deps(context)
    state = context.user_data["tra"]
    state["month"] = month
    suggested = next((x for a, b, x in settle(balances(db.month_entries(month)))
                      if a == state["payer_id"] and b == state["recipient_id"]), None)
    if suggested:
        await send(f"Tháng {month_label(month)}. Số tiền? Bấm gợi ý hoặc gõ số",
                   reply_markup=flow_keyboard("tra", owner, [[(fmt_full(suggested), f"amt:{suggested}")]]))
    else:
        await send(f"Tháng {month_label(month)}. Gõ số tiền")
    return AMOUNT


async def on_amount_button(update: Update, context: Ctx) -> int:
    query = update.callback_query
    await query.answer()
    return await _save(update, context, int(flow_action(query.data).split(":")[1]), query.edit_message_text)


async def on_amount_text(update: Update, context: Ctx) -> int:
    msg = update.effective_message
    amount = parse_amount(msg.text)
    if amount is None:
        await msg.reply_text("Không hiểu số tiền, ví dụ: 100k, 1tr2, 150000")
        return AMOUNT
    return await _save(update, context, amount, msg.reply_text)


async def _save(update: Update, context: Ctx, amount: int, send) -> int:
    _, db = deps(context)
    state = context.user_data.pop("tra")
    entry = db.add_payment(state["payer_id"], state["recipient_id"], update.effective_user.id, amount,
                           state["month"], today_vn())
    await post_entry(context, entry, send)
    return END


def build_tra_handlers(grp: filters.BaseFilter) -> list[BaseHandler]:
    private = filters.ChatType.PRIVATE
    return [
        # Gõ /tra trong nhóm hay chat riêng đều bắt đầu luồng; các bước diễn ra trong chat riêng
        # (per_chat=False: theo dõi theo người, không theo chat), kết quả gửi lại nhóm.
        ConversationHandler(
            entry_points=[CommandHandler("tra", start, grp | private),
                          CommandHandler("start", start, private & filters.Regex(r"^/start tra(_\d+)?$"))],
            states={
                RECIPIENT: [CallbackQueryHandler(on_recipient, pattern=r"^tra:\d+:to:\d+$")],
                MONTH: [CallbackQueryHandler(on_month, pattern=r"^tra:\d+:(m:\d{4}-\d{2}|other)$")],
                MONTH_TEXT: [MessageHandler(TEXT & private, on_month_text)],
                AMOUNT: [CallbackQueryHandler(on_amount_button, pattern=r"^tra:\d+:amt:\d+$"),
                         MessageHandler(TEXT & private, on_amount_text)],
                ConversationHandler.TIMEOUT: [
                    TypeHandler(Update, end_flow("tra", "⏱ Đã huỷ /tra vì quá 10 phút")),
                ],
            },
            fallbacks=[CommandHandler("huy", end_flow("tra", "Đã huỷ /tra"), private)],
            per_chat=False,
            conversation_timeout=600,
            allow_reentry=True,  # gõ lại /tra giữa chừng thì bắt đầu lại, không im lặng
        ),
    ]
