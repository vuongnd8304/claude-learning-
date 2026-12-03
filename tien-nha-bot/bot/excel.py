import io
from pathlib import Path

from openpyxl import Workbook
from openpyxl.drawing.image import Image as XlImage
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from PIL import Image

from .dates import month_label
from .ledger import balances, entry_deltas, settle, share_of
from .models import CATEGORIES, Entry, Member
from .money import fmt_money

HEAD = ["Ngày", "Người trả", "Loại", "Số tiền", "Tham gia", "Mỗi người", "Ảnh"]
WIDTHS = [7, 20, 11, 12, 32, 11, 22]
PHOTO_COL = HEAD.index("Ảnh") + 1
THUMB_PX = 80
BOLD = Font(bold=True)


def build_month_report(month: str, entries: list[Entry], members: dict[int, Member],
                       photos: dict[int, bytes], out_path: Path) -> None:
    """`photos`: ảnh hoá đơn đã tải sẵn, theo id khoản (khoản không có ảnh thì không có trong dict)."""
    def name(uid: int) -> str:
        return members[uid].name if uid in members else str(uid)

    bal = balances(entries)
    people = [uid for uid in members if uid in bal]
    wb = Workbook()
    ws = wb.active
    ws.title = month_label(month)
    ws.append(HEAD + [name(uid) for uid in people])
    for cell in ws[1]:
        cell.font = BOLD
    ws.freeze_panes = "A2"

    for e in entries:
        if e.kind == "payment":
            row = [f"{e.day:%d/%m}", f"{name(e.payer_id)} → {name(e.recipient_id)}", "Trả nợ", e.amount,
                   None, None, None]
        else:
            row = [f"{e.day:%d/%m}", name(e.payer_id), e.category, e.amount,
                   ", ".join(name(uid) for uid in e.participants), share_of(e), None]
        deltas = entry_deltas(e)
        ws.append(row + [deltas.get(uid) for uid in people])
        if e.id in photos:
            _add_photo(ws, photos[e.id], ws.max_row)

    expenses = [e for e in entries if e.kind == "expense"]
    ws.append([])
    ws.append(["Tổng chi theo loại"])
    ws.cell(ws.max_row, 1).font = BOLD
    for cat in CATEGORIES:
        ws.append([None, cat, None, sum(e.amount for e in expenses if e.category == cat)])
    ws.append([None, "Cả tháng", None, sum(e.amount for e in expenses)])
    ws.cell(ws.max_row, 2).font = BOLD
    ws.append(["Số dư cuối tháng"] + [None] * (len(HEAD) - 1) + [bal[uid] for uid in people])
    ws.cell(ws.max_row, 1).font = BOLD
    moves = " · ".join(f"{name(a)} → {name(b)} {fmt_money(x)}" for a, b, x in settle(bal))
    ws.append(["Cần chuyển:", moves or "Đã xong"])
    ws.cell(ws.max_row, 1).font = BOLD

    for row in ws.iter_rows(min_row=2):
        for cell in row:
            if isinstance(cell.value, int):
                cell.number_format = "+#,##0;-#,##0;0" if cell.column > len(HEAD) else "#,##0"
    for i, width in enumerate(WIDTHS + [12] * len(people), start=1):
        ws.column_dimensions[get_column_letter(i)].width = width
    wb.save(out_path)


def _add_photo(ws, image: bytes, row: int) -> None:
    try:
        with Image.open(io.BytesIO(image)) as im:
            im.thumbnail((THUMB_PX * 2, THUMB_PX))
            buf = io.BytesIO()
            im.convert("RGB").save(buf, "JPEG")
    except OSError:
        return  # ảnh hỏng: để trống ô
    ws.add_image(XlImage(io.BytesIO(buf.getvalue())), f"{get_column_letter(PHOTO_COL)}{row}")
    ws.row_dimensions[row].height = THUMB_PX * 0.75  # px -> point
