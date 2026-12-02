from dataclasses import dataclass
from datetime import date

CATEGORIES = ["Ăn", "Nhà", "Quỹ", "Điện nước", "Khác"]


@dataclass(frozen=True)
class Member:
    user_id: int
    name: str
    username: str | None  # chữ thường, không có "@"


@dataclass
class Entry:
    id: int
    kind: str  # "expense" | "payment"
    month: str  # "YYYY-MM": tháng tính sổ
    day: date
    payer_id: int
    recipient_id: int | None  # chỉ trả nợ
    category: str | None  # chỉ khoản chi
    amount: int  # đồng
    participants: list[int]  # chỉ khoản chi
    photo_path: str | None  # tương đối so với data_dir
    created_by: int
    message_id: int | None
    deleted: bool
