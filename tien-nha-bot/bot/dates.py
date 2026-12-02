import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

VN = ZoneInfo("Asia/Ho_Chi_Minh")


def today_vn() -> date:
    return datetime.now(VN).date()


def month_of(d: date) -> str:
    return f"{d.year}-{d.month:02d}"


def month_label(month: str) -> str:
    year, m = month.split("-")
    return f"{m}-{year}"


def _year_for(month: int, today: date) -> int:
    # Không ghi năm: lấy tháng đó gần nhất không ở tương lai.
    return today.year if month <= today.month else today.year - 1


def parse_month(text: str | None, today: date) -> str | None:
    s = (text or "").strip()
    if not s:
        return month_of(today)
    m = re.fullmatch(r"(\d{1,2})(?:[-/](\d{4}))?", s)
    if not m or not 1 <= int(m[1]) <= 12:
        return None
    month = int(m[1])
    year = int(m[2]) if m[2] else _year_for(month, today)
    if (year, month) > (today.year, today.month):
        return None
    return f"{year}-{month:02d}"


def parse_day(text: str, today: date) -> date | None:
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})(?:/(\d{4}))?", text.strip())
    if not m:
        return None
    day, month = int(m[1]), int(m[2])
    try:
        d = date(int(m[3]) if m[3] else _year_for(month, today), month, day)
    except ValueError:
        return None
    return d if d <= today else None
