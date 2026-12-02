import re
from decimal import Decimal

_SUFFIXED = re.compile(r"(\d+(?:[.,]\d+)?)(k|tr)(\d*)")
_PLAIN = re.compile(r"\d{1,3}(?:[.,]\d{3})+|\d+")


def parse_amount(text: str) -> int | None:
    """'500k', '1tr2', '1.5tr', '500.000', '500000' -> đồng; không hiểu hoặc <= 0 -> None."""
    s = text.strip().lower().replace(" ", "")
    if m := _SUFFIXED.fullmatch(s):
        num, unit, tail = m.groups()
        if tail and (unit != "tr" or not num.isdigit()):
            return None
        value = Decimal(num.replace(",", ".") + (f".{tail}" if tail else ""))  # "1tr2" = 1.2 triệu
        n = int(value * (1_000_000 if unit == "tr" else 1000))
    elif _PLAIN.fullmatch(s):
        n = int(re.sub(r"[.,]", "", s))
    else:
        return None
    return n if n > 0 else None


def _dots(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def fmt_money(n: int, signed: bool = False) -> str:
    """Dạng ngắn cho tin nhắn: 500k, 1.200k, 33.333đ; signed thêm '+'."""
    sign = "−" if n < 0 else ("+" if signed and n > 0 else "")
    a = abs(n)
    if a == 0:
        return "0"
    return sign + (f"{_dots(a // 1000)}k" if a % 1000 == 0 else f"{_dots(a)}đ")


def fmt_full(n: int) -> str:
    return f"{_dots(n)}đ"
