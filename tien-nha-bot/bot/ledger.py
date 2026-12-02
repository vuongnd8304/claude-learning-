from .models import Entry


def share_of(e: Entry) -> int:
    return e.amount // len(e.participants)


def entry_deltas(e: Entry) -> dict[int, int]:
    """Thay đổi số dư mỗi người do một dòng sổ; tổng luôn bằng 0."""
    if e.kind == "payment":
        return {e.payer_id: e.amount, e.recipient_id: -e.amount}
    share = share_of(e)
    deltas = {e.payer_id: share * len(e.participants)}  # phần dư lẻ (< n đồng) người trả tự chịu
    for uid in e.participants:
        deltas[uid] = deltas.get(uid, 0) - share
    return deltas


def balances(entries: list[Entry]) -> dict[int, int]:
    bal: dict[int, int] = {}
    for e in entries:
        if e.deleted:
            continue
        for uid, d in entry_deltas(e).items():
            bal[uid] = bal.get(uid, 0) + d
    return bal


def settle(bal: dict[int, int]) -> list[tuple[int, int, int]]:
    """Gợi ý chuyển khoản (người trả, người nhận, số tiền): ghép người âm nhất với người dương nhất."""
    debt = {uid: -b for uid, b in bal.items() if b < 0}
    credit = {uid: b for uid, b in bal.items() if b > 0}
    moves = []
    while debt and credit:
        d = max(debt, key=lambda uid: (debt[uid], -uid))
        c = max(credit, key=lambda uid: (credit[uid], -uid))
        x = min(debt[d], credit[c])
        moves.append((d, c, x))
        for book, uid in ((debt, d), (credit, c)):
            book[uid] -= x
            if not book[uid]:
                del book[uid]
    return moves
