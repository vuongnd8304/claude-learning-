import sqlite3
from datetime import date, datetime
from pathlib import Path

from .dates import VN, month_of
from .models import Entry, Member

SCHEMA = """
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


def _now() -> str:
    return datetime.now(VN).isoformat(timespec="seconds")


class Db:
    def __init__(self, path: Path) -> None:
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript(SCHEMA)

    def upsert_member(self, user_id: int, name: str, username: str | None) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO members(user_id, name, username, joined_at) VALUES(?, ?, ?, ?) "
                "ON CONFLICT(user_id) DO UPDATE SET name = excluded.name, username = excluded.username",
                (user_id, name, username, _now()),
            )

    def member(self, user_id: int) -> Member | None:
        row = self.conn.execute(
            "SELECT user_id, name, username FROM members WHERE user_id = ?", (user_id,)
        ).fetchone()
        return Member(*row) if row else None

    def member_by_username(self, username: str) -> Member | None:
        row = self.conn.execute(
            "SELECT user_id, name, username FROM members WHERE username = ?",
            (username.lstrip("@").lower(),),
        ).fetchone()
        return Member(*row) if row else None

    def members(self) -> list[Member]:
        rows = self.conn.execute("SELECT user_id, name, username FROM members ORDER BY joined_at, user_id")
        return [Member(*row) for row in rows]

    def add_expense(self, payer_id: int, created_by: int, amount: int, category: str, day: date,
                    participants: list[int], photo_path: str | None) -> Entry:
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO entries(kind, month, day, payer_id, category, amount, photo_path, created_by, created_at) "
                "VALUES('expense', ?, ?, ?, ?, ?, ?, ?, ?)",
                (month_of(day), day.isoformat(), payer_id, category, amount, photo_path, created_by, _now()),
            )
            self.conn.executemany(
                "INSERT INTO participants(entry_id, user_id) VALUES(?, ?)",
                [(cur.lastrowid, uid) for uid in participants],
            )
        return self.entry(cur.lastrowid)

    def add_payment(self, payer_id: int, recipient_id: int, created_by: int, amount: int,
                    month: str, day: date) -> Entry:
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO entries(kind, month, day, payer_id, recipient_id, amount, created_by, created_at) "
                "VALUES('payment', ?, ?, ?, ?, ?, ?, ?)",
                (month, day.isoformat(), payer_id, recipient_id, amount, created_by, _now()),
            )
        return self.entry(cur.lastrowid)

    def set_message_id(self, entry_id: int, message_id: int) -> None:
        with self.conn:
            self.conn.execute("UPDATE entries SET message_id = ? WHERE id = ?", (message_id, entry_id))

    def entry(self, entry_id: int) -> Entry | None:
        row = self.conn.execute("SELECT * FROM entries WHERE id = ?", (entry_id,)).fetchone()
        return self._entry(row) if row else None

    def change_day(self, entry_id: int, day: date) -> Entry:
        with self.conn:
            self.conn.execute(
                "UPDATE entries SET day = ?, month = ? WHERE id = ? AND kind = 'expense'",
                (day.isoformat(), month_of(day), entry_id),
            )
        return self.entry(entry_id)

    def delete(self, entry_id: int) -> None:
        with self.conn:
            self.conn.execute(
                "UPDATE entries SET deleted_at = ? WHERE id = ? AND deleted_at IS NULL", (_now(), entry_id)
            )

    def month_entries(self, month: str) -> list[Entry]:
        rows = self.conn.execute(
            "SELECT * FROM entries WHERE month = ? AND deleted_at IS NULL ORDER BY day, id", (month,)
        ).fetchall()
        return [self._entry(row) for row in rows]

    def months(self) -> list[str]:
        rows = self.conn.execute(
            "SELECT DISTINCT month FROM entries WHERE deleted_at IS NULL ORDER BY month DESC"
        )
        return [row[0] for row in rows]

    def log(self, user_id: int, action: str, detail: str) -> None:
        """Nhật ký hoạt động cho admin (/nhatky): ai làm gì, lúc nào."""
        with self.conn:
            self.conn.execute("INSERT INTO logs(at, user_id, action, detail) VALUES(?, ?, ?, ?)",
                              (_now(), user_id, action, detail))

    def logs(self, limit: int) -> list[tuple[str, int, str, str]]:
        """`limit` dòng mới nhất, xếp từ cũ đến mới: (at, user_id, action, detail)."""
        rows = self.conn.execute(
            "SELECT at, user_id, action, detail FROM logs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [tuple(row) for row in reversed(rows)]

    def log(self, user_id: int, action: str, detail: str) -> None:
        """Nhật ký hoạt động cho admin (/nhatky): ai làm gì, lúc nào."""
        with self.conn:
            self.conn.execute("INSERT INTO logs(at, user_id, action, detail) VALUES(?, ?, ?, ?)",
                              (_now(), user_id, action, detail))

    def logs(self, limit: int) -> list[tuple[str, int, str, str]]:
        """`limit` dòng mới nhất, xếp từ cũ đến mới: (at, user_id, action, detail)."""
        rows = self.conn.execute(
            "SELECT at, user_id, action, detail FROM logs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [tuple(row) for row in reversed(rows)]

    def backup_to(self, dest: Path) -> None:
        out = sqlite3.connect(dest)
        try:
            self.conn.backup(out)
        finally:
            out.close()

    def _entry(self, row: sqlite3.Row) -> Entry:
        participants = [r[0] for r in self.conn.execute(
            "SELECT user_id FROM participants WHERE entry_id = ? ORDER BY rowid", (row["id"],)
        )]
        return Entry(
            id=row["id"], kind=row["kind"], month=row["month"], day=date.fromisoformat(row["day"]),
            payer_id=row["payer_id"], recipient_id=row["recipient_id"], category=row["category"],
            amount=row["amount"], participants=participants, photo_path=row["photo_path"],
            created_by=row["created_by"], message_id=row["message_id"], deleted=row["deleted_at"] is not None,
        )
