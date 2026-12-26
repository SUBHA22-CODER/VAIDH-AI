"""SQLite access. WAL for the workspace; `tx()` gives all-or-nothing writes."""
import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

HERE = Path(__file__).parent


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


def dumps(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False, sort_keys=True, default=str)


class Database:
    def __init__(self, path: str | Path, schema: str = "schema.sql"):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        # The API serves sync routes from a thread pool. All threads share this connection, so a transaction in one must keep the others out.
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(self.path, isolation_level=None, check_same_thread=False, timeout=15)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.executescript((HERE / schema).read_text(encoding="utf-8"))

    def all(self, sql: str, args: Iterable = ()) -> list[dict]:
        with self.lock:
            return [dict(r) for r in self.conn.execute(sql, tuple(args)).fetchall()]

    def one(self, sql: str, args: Iterable = ()) -> dict | None:
        with self.lock:
            r = self.conn.execute(sql, tuple(args)).fetchone()
        return dict(r) if r else None

    def run(self, sql: str, args: Iterable = ()) -> int:
        with self.lock:
            return self.conn.execute(sql, tuple(args)).rowcount

    def insert(self, table: str, row: dict, replace: bool = False) -> None:
        cols = ",".join(f'"{c}"' for c in row)
        verb = "INSERT OR REPLACE" if replace else "INSERT"
        vals = [dumps(v) if isinstance(v, (dict, list)) else v for v in row.values()]
        with self.lock:
            self.conn.execute(f"{verb} INTO {table}({cols}) VALUES({','.join('?' * len(row))})", vals)

    @contextmanager
    def tx(self):
        with self.lock:
            if self.conn.in_transaction:  # nested: join the outer transaction
                yield self
                return
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                yield self
                self.conn.execute("COMMIT")
            except BaseException:
                if self.conn.in_transaction:  # a full disk can make SQLite undo the transaction by itself
                    self.conn.execute("ROLLBACK")
                raise

    def get_state(self, key: str, default: Any = None) -> Any:
        r = self.one("SELECT value FROM runtime_state WHERE key=?", (key,))
        return json.loads(r["value"]) if r else default

    def set_state(self, key: str, value: Any) -> None:
        self.run("INSERT INTO runtime_state VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, dumps(value)))

    def audit(self, actor_id: str, event: str, detail: Any) -> None:
        self.insert("audit_log", {"actor_id": actor_id, "event": event, "detail_json": dumps(detail), "created_at": now()})

    def close(self) -> None:
        with self.lock:
            self.conn.close()
