"""/timkiem: liệt kê các khoản đã ghi (lọc theo tháng, loại, người) để xem và xoá khoản sai."""
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import TelegramError
from telegram.ext import BaseHandler, CallbackQueryHandler, CommandHandler, filters

from .common import (Ctx, can_modify, delete_entry, deps, one_line, open_private, render_entry,
                     require_member)
from .dates import month_label, month_of, parse_month, today_vn
from .db import Db
from .quick import message_tokens

PAGE = 10
KINDS = {"chi": "expense", "tra": "payment"}
KIND_LABEL = {"expense": "khoản chi", "payment": "trả nợ", None: "chi + trả nợ"}
USAGE = "Mẫu: /timkiem [tháng] [chi|tra] [@người] — vd. /timkiem 11 chi"


def _parse(update: Update, context: Ctx, me: int) -> dict | str:
    """Bộ lọc từ lệnh. Người thường: chỉ khoản của mình. Admin: mặc định mọi người, @người để lọc."""
    cfg, db = deps(context)
    is_admin = me == cfg.admin_id
    state = {"month": month_of(today_vn()), "kind": None, "who": None if is_admin else me, "page": 0,
             "admin": is_admin}
    for kind, value in message_tokens(update.effective_message):
        word = str(value).lower()
        if kind == "word" and word in ("timkiem", "me"):  # "timkiem": mở từ link /start timkiem
            if word == "me":
                state["who"] = me
        elif kind == "word" and word in KINDS:
            state["kind"] = KINDS[word]
        elif kind == "word":
            if not (month := parse_month(word, today_vn())):
                return f"Không hiểu \"{value}\". {USAGE}"
            state["month"] = month
        else:
            target = db.member(value) if kind == "user" else db.member_by_username(word)
            if not target:
                return "Không tìm thấy người được nhắc trong danh sách"
            if not is_admin and target.user_id != me:
                return "Chỉ admin xem được các khoản của người khác"
            state["who"] = target.user_id
    return state


def _shift(month: str, delta: int) -> str:
    year, m = map(int, month.split("-"))
    year, m = divmod(year * 12 + m - 1 + delta, 12)
    return f"{year}-{m + 1:02d}"


def _render(db: Db, state: dict) -> tuple[str, InlineKeyboardMarkup]:
    members = {m.user_id: m for m in db.members()}
    month = state["month"]
    entries = [e for e in db.month_entries(month)
               if (state["kind"] is None or e.kind == state["kind"])
               and (state["who"] is None or state["who"] in (e.created_by, e.payer_id))]
    who = "mọi người" if state["who"] is None else members[state["who"]].name
    lines = [f"🔎 Tháng {month_label(month)} · {KIND_LABEL[state['kind']]} · {who}: {len(entries)} khoản"]
    rows = []
    if entries:
        pages = (len(entries) - 1) // PAGE + 1
        state["page"] = page = min(state["page"], pages - 1)
        first = page * PAGE
        chunk = entries[first:first + PAGE]
        lines += [""] + [f"{first + i + 1}. {render_entry(e, members).replace(chr(10), ' · ')}"
                         for i, e in enumerate(chunk)]
        picked = state.setdefault("picked", set())
        buttons = [InlineKeyboardButton(f"✅ {first + i + 1}" if e.id in picked else str(first + i + 1),
                                        callback_data=f"s:tog:{e.id}")
                   for i, e in enumerate(chunk)]
        rows = [buttons[i:i + 5] for i in range(0, len(buttons), 5)]
        nav = ([InlineKeyboardButton("◀ Trước", callback_data=f"s:pg:{page - 1}")] if page > 0 else []) + \
              ([InlineKeyboardButton("Sau ▶", callback_data=f"s:pg:{page + 1}")] if page < pages - 1 else [])
        if nav:
            rows.append(nav)
            lines.append(f"\nTrang {page + 1}/{pages}")
        if picked:
            rows.append([InlineKeyboardButton(f"🗑 Xoá {len(picked)} khoản đã chọn", callback_data="s:ask:0"),
                         InlineKeyboardButton("Bỏ chọn", callback_data="s:clr:0")])
        lines.append("\nBấm số để chọn (✅), chọn được nhiều khoản, rồi bấm 🗑 Xoá.")
    else:
        lines.append(f"\n{USAGE}")
    # Chọn tháng bằng nút; không cho sang tháng tương lai.
    prev, nxt = _shift(month, -1), _shift(month, 1)
    rows.append([InlineKeyboardButton(f"◀ {month_label(prev)}", callback_data=f"s:mon:{prev}")]
                + ([InlineKeyboardButton(f"{month_label(nxt)} ▶", callback_data=f"s:mon:{nxt}")]
                   if nxt <= month_of(today_vn()) else []))
    if state.get("admin") and entries:
        rows.append([InlineKeyboardButton(f"🗑 Xoá cả tháng {month_label(month)}", callback_data=f"adm:ask:{month}")])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


async def cmd_timkiem(update: Update, context: Ctx) -> None:
    me = await require_member(update, context)
    if not me:
        return
    state = _parse(update, context, me.user_id)
    if isinstance(state, str):
        await update.effective_message.reply_text(state)
        return
    context.user_data["search"] = state
    _, db = deps(context)
    text, markup = _render(db, state)
    await open_private(update, context, "timkiem", me, text, markup)


async def on_search_button(update: Update, context: Ctx) -> None:
    query = update.callback_query
    cfg, db = deps(context)
    state = context.user_data.get("search")
    if not state:
        await query.answer("Danh sách đã cũ, gõ lại /timkiem")
        return
    _, action, arg = query.data.split(":")
    picked: set[int] = state.setdefault("picked", set())
    note = None
    if action == "pg":
        state["page"] = int(arg)
    elif action == "mon":
        state["month"], state["page"] = arg, 0
        picked.clear()  # đổi tháng: chọn lại từ đầu
    elif action == "tog":
        picked ^= {int(arg)}
    elif action == "clr":
        picked.clear()
    elif action == "ask":
        members = {m.user_id: m for m in db.members()}
        chosen = [e for e in (db.entry(i) for i in sorted(picked)) if e and not e.deleted]
        if not chosen:
            picked.clear()
            note = "Chưa chọn khoản nào"
        else:
            await query.answer()
            lines = [one_line(e, members) for e in chosen[:15]]
            if len(chosen) > 15:
                lines.append(f"… và {len(chosen) - 15} khoản nữa")
            await query.edit_message_text(
                f"Xoá {len(chosen)} khoản này?\n\n" + "\n".join(lines),
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton(f"🗑 Xoá {len(chosen)} khoản", callback_data="s:del:0"),
                    InlineKeyboardButton("Không", callback_data="s:back:0"),
                ]]),
            )
            return
    elif action == "del":
        done = skipped = 0
        for entry_id in sorted(picked):
            entry = db.entry(entry_id)
            if not entry or entry.deleted:
                continue
            if not can_modify(entry, query.from_user.id, cfg.admin_id):
                skipped += 1
                continue
            await delete_entry(context, entry_id, query.from_user.id)
            done += 1
        picked.clear()
        note = f"Đã xoá {done} khoản" + (f", bỏ qua {skipped} khoản không có quyền" if skipped else "")
    await query.answer(note)
    text, markup = _render(db, state)
    try:
        await query.edit_message_text(text, reply_markup=markup)
    except TelegramError:
        pass  # danh sách không đổi ("message is not modified"): bỏ qua


def build_search_handlers(grp: filters.BaseFilter) -> list[BaseHandler]:
    private = filters.ChatType.PRIVATE
    return [
        CommandHandler("timkiem", cmd_timkiem, grp | private),
        CommandHandler("xoa", cmd_timkiem, grp | private),  # /xoa: mở cùng danh sách để chọn khoản cần xoá
        # Người chưa Start với bot bấm nút mở chat riêng -> /start timkiem
        CommandHandler("start", cmd_timkiem, private & filters.Regex(r"^/start timkiem$")),
        CallbackQueryHandler(on_search_button, pattern=r"^s:"),
    ]
