"""Lịch việc nhà lấy từ Google Sheet: báo vào nhóm lúc 6h (hôm nay) và 23h (ngày mai), xem tay bằng /lich."""
import csv
import io
import logging
import re
from datetime import date, timedelta

import httpx
from telegram import Update
from telegram.error import TelegramError

from .common import Ctx, deps
from .dates import today_vn

log = logging.getLogger(__name__)
WEEKDAYS = ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật"]


def csv_url(sheet_url: str) -> str:
    """Link Google Sheet bình thường (…/d/<id>/edit?gid=0) -> link tải CSV của đúng trang tính."""
    sheet_id = re.search(r"/d/([\w-]+)", sheet_url)
    if not sheet_id:
        raise ValueError("CHORES_SHEET_URL không phải link Google Sheet")
    gid = m[1] if (m := re.search(r"gid=(\d+)", sheet_url)) else "0"
    return f"https://docs.google.com/spreadsheets/d/{sheet_id[1]}/export?format=csv&gid={gid}"


async def _rows(context: Ctx) -> list[list[str]] | None:
    """Tải sheet (sheet phải để chế độ 'ai có link cũng xem được'); lỗi thì dùng bản tải lần trước."""
    cfg, _ = deps(context)
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=20) as client:
            resp = await client.get(csv_url(cfg.chores_sheet_url))
            resp.raise_for_status()
        context.bot_data["chores_csv"] = resp.content.decode("utf-8")
    except Exception as e:
        log.warning("Không tải được lịch việc nhà: %s: %s", type(e).__name__, e)
    text = context.bot_data.get("chores_csv")
    return list(csv.reader(io.StringIO(text))) if text else None


def chores_text(rows: list[list[str]], day: date) -> str:
    """Bảng "Theo ngày": hàng tiêu đề bắt đầu bằng "Thứ", mỗi hàng sau là một ngày (Thứ 2 … Thứ 7)."""
    name = WEEKDAYS[day.weekday()]
    title = f"{name} ({day:%d/%m})"
    header = next((r for r in rows if r and r[0].strip() == "Thứ"), None)
    row = next((r for r in rows if r and r[0].strip() == name), None)
    if header and row:
        lines = [f"• {h.strip()}: {v.strip()}" for h, v in zip(header[1:], row[1:]) if h.strip() and v.strip()]
        return f"{title}\n" + "\n".join(lines)
    # Ngày không có trong bảng (vd. Chủ nhật): dùng ghi chú trong sheet nếu có, như "Chủ nhật ăn lẩu".
    note = next((c.strip() for r in rows for c in r if c.strip().startswith(name)), None)
    return f"{title}\n{note or 'Không có lịch việc nhà'}"


async def job_chores(context: Ctx) -> None:
    cfg, _ = deps(context)
    offset = context.job.data  # 0: sáng báo hôm nay, 1: tối báo ngày mai
    rows = await _rows(context)
    if not rows:
        return
    head = "☀️ Việc nhà hôm nay" if offset == 0 else "🌙 Việc nhà ngày mai"
    try:
        await context.bot.send_message(cfg.group_id, f"{head} – {chores_text(rows, today_vn() + timedelta(days=offset))}")
    except TelegramError:
        log.exception("Không gửi được lịch việc nhà vào nhóm")


async def cmd_lich(update: Update, context: Ctx) -> None:
    """/lich: việc nhà hôm nay; /lich mai: ngày mai."""
    cfg, _ = deps(context)
    msg = update.effective_message
    if not cfg.chores_sheet_url:
        await msg.reply_text("Chưa cài lịch việc nhà (thiếu CHORES_SHEET_URL trong .env)")
        return
    rows = await _rows(context)
    if not rows:
        await msg.reply_text("Không tải được Google Sheet lịch việc nhà, thử lại sau")
        return
    tomorrow = bool(context.args) and context.args[0].lower() in ("mai", "ngaymai")
    head = "🌙 Việc nhà ngày mai" if tomorrow else "☀️ Việc nhà hôm nay"
    await msg.reply_text(f"{head} – {chores_text(rows, today_vn() + timedelta(days=int(tomorrow)))}")
