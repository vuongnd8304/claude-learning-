"""Chuyển sổ từ file SQLite trên máy lên Postgres (Neon), chạy một lần:

    .venv\\Scripts\\python -m bot.migrate "postgresql://...neon.tech/neondb?sslmode=require"

Sổ trên Neon phải đang trống (chưa chạy bot trên Render lần nào, hoặc chưa ai /join ở đó).
"""
import sys

from .config import ROOT
from .db import Db


def main() -> None:
    if len(sys.argv) != 2 or not sys.argv[1].startswith(("postgres://", "postgresql://")):
        raise SystemExit(__doc__)
    source = Db(ROOT / "data" / "bot.db")
    data = source.dump()
    target = Db(sys.argv[1])
    target.load(data)
    print("Đã chuyển: " + ", ".join(f"{table} {len(rows)} dòng" for table, rows in data.items()))
    print("Lưu ý: ảnh hoá đơn ghi trước đây nằm trên máy, không lên Excel khi bot chạy trên Render.")


if __name__ == "__main__":
    main()
