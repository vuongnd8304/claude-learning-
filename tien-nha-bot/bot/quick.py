"""Ghi nhanh một dòng: /chi [me|@người_trả] <số tiền> <loại> [@người @người ...]."""
import re
import unicodedata
from dataclasses import dataclass

from telegram import Message, MessageEntity

from .db import Db
from .models import Member
from .money import parse_amount

# Gõ không dấu, có hay không chữ "tien" đều được: an, tienan, diennuoc, ...
CATEGORY_ALIASES = {
    "an": "Ăn", "nha": "Nhà", "quy": "Quỹ",
    "diennuoc": "Điện nước", "dien": "Điện nước", "nuoc": "Điện nước", "dn": "Điện nước",
    "khac": "Khác",
}
CATEGORY_HELP = "an, nha, quy, diennuoc, khac"
_TOKEN = re.compile(r"@[A-Za-z0-9_]{1,32}|\S+")  # "@a@b@c" tách thành @a, @b, @c


@dataclass
class QuickChi:
    payer: Member
    amount: int
    category: str
    participants: list[int] | None  # None = cả nhà


def category_of(word: str) -> str | None:
    s = unicodedata.normalize("NFD", word.lower().replace("đ", "d"))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").removeprefix("tien")
    return CATEGORY_ALIASES.get(s)


def _py_index(text: str, utf16_offset: int) -> int:
    # Offset của Telegram tính theo UTF-16; đổi sang chỉ số chuỗi Python.
    return len(text.encode("utf-16-le")[: utf16_offset * 2].decode("utf-16-le"))


def message_tokens(msg: Message) -> list[tuple[str, object]]:
    """Các phần sau lệnh, theo thứ tự: ("user", id) | ("mention", "@abc") | ("word", "160k")."""
    text = msg.text or ""
    items: list[tuple[int, str, object]] = []  # (vị trí, loại, giá trị)
    blanked = text
    # Người không có username: Telegram gắn entity text_mention (mang sẵn user id) lên tên hiển thị.
    for ent in msg.entities:
        if ent.type == MessageEntity.TEXT_MENTION:
            start, end = _py_index(text, ent.offset), _py_index(text, ent.offset + ent.length)
            items.append((start, "user", ent.user.id))
            blanked = blanked[:start] + " " * (end - start) + blanked[end:]
    for m in _TOKEN.finditer(blanked):
        items.append((m.start(), "mention" if m.group().startswith("@") else "word", m.group()))
    items.sort(key=lambda it: it[0])
    return [(kind, value) for _, kind, value in items[1:]]  # bỏ chính lệnh


def parse_quick(msg: Message, db: Db, sender_id: int) -> QuickChi | str | None:
    """None: không có số tiền -> dùng luồng hỏi từng bước. str: câu báo lỗi. QuickChi: đủ để lưu ngay."""
    tokens = message_tokens(msg)

    amount_at = next((i for i, (kind, value) in enumerate(tokens)
                      if kind == "word" and parse_amount(value) is not None), None)
    if amount_at is None:
        return None

    def who(kind: str, value: object) -> Member | str:
        if kind == "word" and str(value).lower() == "me":
            member = db.member(sender_id)
        elif kind == "user":
            member = db.member(value)
        elif kind == "mention":
            member = db.member_by_username(str(value))
        else:
            return f"Không hiểu \"{value}\""
        return member or f"Không tìm thấy {value if kind != 'user' else 'người được nhắc'} trong danh sách, người đó cần gõ /join"

    before, after = tokens[:amount_at], tokens[amount_at + 1:]
    if not before:
        payer = db.member(sender_id)
    elif len(before) == 1:
        payer = who(*before[0])
    else:
        return "Trước số tiền chỉ ghi một người trả (me hoặc @tên)"
    if isinstance(payer, str):
        return payer

    category = None
    people: list[int] = []
    for kind, value in after:
        if kind == "word" and (cat := category_of(str(value))):
            if category:
                return "Chỉ ghi một loại"
            category = cat
            continue
        person = who(kind, value)
        if isinstance(person, str):
            return person
        people.append(person.user_id)
    if not category:
        return f"Thiếu loại tiền, gõ một trong: {CATEGORY_HELP}"

    participants = None
    if people:
        chosen = {payer.user_id, *people}  # người cùng dùng với người trả
        participants = [m.user_id for m in db.members() if m.user_id in chosen]
    return QuickChi(payer, parse_amount(tokens[amount_at][1]), category, participants)
