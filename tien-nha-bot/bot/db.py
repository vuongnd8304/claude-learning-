"""Sổ chi tiêu: SQLite (chạy trên máy) hoặc Postgres/Neon (chạy trên Render, khi có DATABASE_URL)."""
import logging
import sqlite3
from datetime import date, datetime
from pathlib import Path

from .dates import VN, month_of
from .models import Entry, Member

log = logging.getLogger(__name__)

TABLES = ["members", "entries", "participants", "logs"]  # thứ tự chép dữ liệu (theo khoá ngoại)

SCHEMA_SQLITE = """
CREATE TABLE IF NOT EXISTS members(
  user_id INTEGER PRIMARY KEY, name TEXT NOT NULL, username TEXT, joined_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS entries(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  kind TEXT NOT NULL CHECK(kind IN ('expense','payment')),
  month TEXT NOT NULL, day TEXT NOT NULL,
  payer_id INTEGER NOT NULL REFERENCES members(user_id),
  recipient_id INTEGER REFERENCES members(user_id),
  category TEXT, amount INTEGER NOT NULL CHECK(amount > 0), photo_path TEXT,
  created_by INTEGER NOT NULL, created_at TEXT NOT NULL, deleted_at TEXT, message_id INTEGER);
CREATE TABLE IF NOT EXISTS participants(
  entry_id INTEGER NOT NULL REFERENCES entries(id),
  user_id INTEGER NOT NULL REFERENCES members(user_id),
  PRIMARY KEY(entry_id, user_id));
CREATE TABLE IF NOT EXISTS logs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, user_id INTEGER NOT NULL,
  action TEXT NOT NULL, detail TEXT NOT NULL);
"""

# Postgres: id Telegram vượt 32 bit -> BIGINT.
SCHEMA_PG = """
CREATE TABLE IF NOT EXISTS members(
  user_id BIGINT PRIMARY KEY, name TEXT NOT NULL, username TEXT, joined_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS entries(
  id BIGSERIAL PRIMARY KEY,
  kind TEXT NOT NULL CHECK(kind IN ('expense','payment')),
  month TEXT NOT NULL, day TEXT NOT NULL,
  payer_id BIGINT NOT NULL REFERENCES members(user_id),
  recipient_id BIGINT REFERENCES members(user_id),
  category TEXT, amount BIGINT NOT NULL CHECK(amount > 0), photo_path TEXT,
  created_by BIGINT NOT NULL, created_at TEXT NOT NULL, deleted_at TEXT, message_id BIGINT);
CREATE TABLE IF NOT EXISTS participants(
  entry_id BIGINT NOT NULL REFERENCES entries(id),
  user_id BIGINT NOT NULL REFERENCES members(user_id),
  PRIMARY KEY(entry_id, user_id));
CREATE TABLE IF NOT EXISTS logs(
  id BIGSERIAL PRIMARY KEY, at TEXT NOT NULL, user_id BIGINT NOT NULL,
  action TEXT NOT NULL, detail TEXT NOT NULL);
"""


def _now() -> str:
    return datetime.now(VN).isoformat(timespec="seconds")


class Db:
    def __init__(self, target: str | Path) -> None:
        """`target`: đường dẫn file SQLite, hoặc chuỗi kết nối postgresql://… (Neon)."""
        self.target = str(target)
        self.pg = self.target.startswith(("postgres://", "postgresql://"))
        self._connect()
        self._script(SCHEMA_PG if self.pg else SCHEMA_SQLITE)

    # ---- kết nối và thực thi ----

    def _connect(self) -> None:
        if self.pg:
            import psycopg
            from psycopg.rows import dict_row
            # prepare_threshold=None: chạy được qua pooler của Neon (PgBouncer).
            self.conn = psycopg.connect(self.target, autocommit=True, row_factory=dict_row,
                                        prepare_threshold=None, connect_timeout=15)
        else:
            self.conn = sqlite3.connect(self.target)
            self.conn.row_factory = sqlite3.Row
            self.conn.execute("PRAGMA foreign_keys=ON")

    def _retry(self, fn):
        """Neon tắt máy khi rảnh 5 phút làm rớt kết nối: nối lại rồi chạy lại một lần."""
        if not self.pg:
            return fn()
        import psycopg
        try:
            return fn()
        except (psycopg.OperationalError, psycopg.InterfaceError):
            log.info("Mất kết nối Postgres, nối lại")
            try:
                self.conn.close()
            except Exception:
                pass
            self._connect()
            return fn()

    def _sql(self, sql: str) -> str:
        return sql.replace("?", "%s") if self.pg else sql

    def _script(self, script: str) -> None:
        if self.pg:
            self._retry(lambda: self.conn.execute(script))
        else:
            self.conn.executescript(script)

    def _all(self, sql: str, params: tuple = ()) -> list:
        return self._retry(lambda: self.conn.execute(self._sql(sql), params).fetchall())

    def _one(self, sql: str, params: tuple = ()):
        return self._retry(lambda: self.conn.execute(self._sql(sql), params).fetchone())

    def _write(self, statements: list[tuple[str, tuple]], returning: bool = False) -> int | None:
        """Chạy các câu lệnh trong một transaction; `returning`: trả id dòng câu đầu vừa chèn.

        Câu sau có thể dùng id đó qua tham số đặc biệt NEW_ID."""
        def run():
            new_id = None
            ctx = self.conn.transaction() if self.pg else self.conn
            with ctx:
                for i, (sql, params) in enumerate(statements):
                    params = tuple(new_id if p is NEW_ID else p for p in params)
                    if i == 0 and returning and self.pg:
                        new_id = self.conn.execute(self._sql(sql) + " RETURNING id", params).fetchone()["id"]
                    else:
                        cur = self.conn.execute(self._sql(sql), params)
                        if i == 0 and returning:
                            new_id = cur.lastrowid
            return new_id
        return self._retry(run)

    # ---- thành viên ----

    def upsert_member(self, user_id: int, name: str, username: str | None) -> None:
        self._write([(
            "INSERT INTO members(user_id, name, username, joined_at) VALUES(?, ?, ?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET name = excluded.name, username = excluded.username",
            (user_id, name, username, _now()),
        )])

    @staticmethod
    def _member(row) -> Member:
        return Member(row["user_id"], row["name"], row["username"])

    def member(self, user_id: int) -> Member | None:
        row = self._one("SELECT user_id, name, username FROM members WHERE user_id = ?", (user_id,))
        return self._member(row) if row else None

    def member_by_username(self, username: str) -> Member | None:
        row = self._one("SELECT user_id, name, username FROM members WHERE username = ?",
                        (username.lstrip("@").lower(),))
        return self._member(row) if row else None

    def members(self) -> list[Member]:
        rows = self._all("SELECT user_id, name, username FROM members ORDER BY joined_at, user_id")
        return [self._member(row) for row in rows]

    # ---- khoản chi / trả nợ ----

    def add_expense(self, payer_id: int, created_by: int, amount: int, category: str, day: date,
                    participants: list[int], photo_path: str | None) -> Entry:
        statements = [(
            "INSERT INTO entries(kind, month, day, payer_id, category, amount, photo_path, created_by, created_at) "
            "VALUES('expense', ?, ?, ?, ?, ?, ?, ?, ?)",
            (month_of(day), day.isoformat(), payer_id, category, amount, photo_path, created_by, _now()),
        )] + [("INSERT INTO participants(entry_id, user_id) VALUES(?, ?)", (NEW_ID, uid)) for uid in participants]
        return self.entry(self._write(statements, returning=True))

    def add_payment(self, payer_id: int, recipient_id: int, created_by: int, amount: int,
                    month: str, day: date) -> Entry:
        new_id = self._write([(
            "INSERT INTO entries(kind, month, day, payer_id, recipient_id, amount, created_by, created_at) "
            "VALUES('payment', ?, ?, ?, ?, ?, ?, ?)",
            (month, day.isoformat(), payer_id, recipient_id, amount, created_by, _now()),
        )], returning=True)
        return self.entry(new_id)

    def set_message_id(self, entry_id: int, message_id: int) -> None:
        self._write([("UPDATE entries SET message_id = ? WHERE id = ?", (message_id, entry_id))])

    def entry(self, entry_id: int) -> Entry | None:
        row = self._one("SELECT * FROM entries WHERE id = ?", (entry_id,))
        return self._entries([row])[0] if row else None

    def change_day(self, entry_id: int, day: date) -> Entry:
        self._write([("UPDATE entries SET day = ?, month = ? WHERE id = ? AND kind = 'expense'",
                      (day.isoformat(), month_of(day), entry_id))])
        return self.entry(entry_id)

    def delete(self, entry_id: int) -> None:
        self._write([("UPDATE entries SET deleted_at = ? WHERE id = ? AND deleted_at IS NULL", (_now(), entry_id))])

    def month_entries(self, month: str) -> list[Entry]:
        rows = self._all("SELECT * FROM entries WHERE month = ? AND deleted_at IS NULL ORDER BY day, id", (month,))
        return self._entries(rows)

    def months(self) -> list[str]:
        rows = self._all("SELECT DISTINCT month FROM entries WHERE deleted_at IS NULL ORDER BY month DESC")
        return [row["month"] for row in rows]

    def _entries(self, rows: list) -> list[Entry]:
        """Dựng Entry, lấy người tham gia của mọi dòng bằng một câu truy vấn (xếp theo thứ tự join)."""
        if not rows:
            return []
        ids = [row["id"] for row in rows]
        marks = ", ".join("?" * len(ids))
        people: dict[int, list[int]] = {i: [] for i in ids}
        for r in self._all(
            f"SELECT p.entry_id, p.user_id FROM participants p JOIN members m ON m.user_id = p.user_id "
            f"WHERE p.entry_id IN ({marks}) ORDER BY m.joined_at, p.user_id", tuple(ids),
        ):
            people[r["entry_id"]].append(r["user_id"])
        return [Entry(
            id=row["id"], kind=row["kind"], month=row["month"], day=date.fromisoformat(row["day"]),
            payer_id=row["payer_id"], recipient_id=row["recipient_id"], category=row["category"],
            amount=row["amount"], participants=people[row["id"]], photo_path=row["photo_path"],
            created_by=row["created_by"], message_id=row["message_id"], deleted=row["deleted_at"] is not None,
        ) for row in rows]

    # ---- nhật ký ----

    def log(self, user_id: int, action: str, detail: str) -> None:
        """Nhật ký hoạt động cho admin (/nhatky): ai làm gì, lúc nào."""
        self._write([("INSERT INTO logs(at, user_id, action, detail) VALUES(?, ?, ?, ?)",
                      (_now(), user_id, action, detail))])

    def logs(self, limit: int) -> list[tuple[str, int, str, str]]:
        """`limit` dòng mới nhất, xếp từ cũ đến mới: (at, user_id, action, detail)."""
        rows = self._all("SELECT at, user_id, action, detail FROM logs ORDER BY id DESC LIMIT ?", (limit,))
        return [(r["at"], r["user_id"], r["action"], r["detail"]) for r in reversed(rows)]

    # ---- sao lưu / chuyển dữ liệu ----

    def dump(self) -> dict[str, list[dict]]:
        return {t: [dict(r) for r in self._all(f"SELECT * FROM {t}")] for t in TABLES}

    def load(self, data: dict[str, list[dict]]) -> None:
        """Chép dữ liệu vào sổ đang trống (dùng cho sao lưu và chuyển SQLite -> Neon)."""
        if self._one("SELECT COUNT(*) AS n FROM entries")["n"] or self._one("SELECT COUNT(*) AS n FROM members")["n"]:
            raise RuntimeError("Sổ đích đã có dữ liệu, dừng để tránh ghi đè")
        statements = []
        for table in TABLES:
            for row in data.get(table, []):
                cols = list(row)
                statements.append((f"INSERT INTO {table}({', '.join(cols)}) VALUES({', '.join('?' * len(cols))})",
                                   tuple(row[c] for c in cols)))
        if self.pg:  # id tự tăng tiếp tục sau id lớn nhất đã chép
            for table in ("entries", "logs"):
                statements.append((f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                                   f"COALESCE((SELECT MAX(id) FROM {table}), 0) + 1, false)", ()))
        self._write(statements)

    def backup_to(self, dest: Path) -> None:
        """Bản sao lưu luôn là file SQLite (mở được bằng bot chạy trên máy)."""
        if not self.pg:
            out = sqlite3.connect(dest)
            try:
                self.conn.backup(out)
            finally:
                out.close()
            return
        copy = Db(dest)
        try:
            copy.load(self.dump())
        finally:
            copy.conn.close()


class _NewId:
    """Chỗ giữ id của dòng vừa chèn ở câu đầu trong Db._write."""


NEW_ID = _NewId()
