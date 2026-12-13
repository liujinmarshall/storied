"""A tiny key/value cache in SQLite so every step can resume and monthly
rebuilds only fetch or summarize what changed."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path


class Cache:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS kv (ns TEXT, k TEXT, v TEXT, PRIMARY KEY (ns, k))")

    def get(self, ns: str, k: str):
        row = self.db.execute("SELECT v FROM kv WHERE ns=? AND k=?", (ns, k)).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, ns: str, k: str, v) -> None:
        self.db.execute("INSERT OR REPLACE INTO kv VALUES (?,?,?)", (ns, k, json.dumps(v, ensure_ascii=False)))

    def put_many(self, ns: str, items: dict) -> None:
        self.db.executemany(
            "INSERT OR REPLACE INTO kv VALUES (?,?,?)",
            [(ns, k, json.dumps(v, ensure_ascii=False)) for k, v in items.items()],
        )
        self.db.commit()

    def all(self, ns: str) -> dict:
        return {k: json.loads(v) for k, v in self.db.execute("SELECT k, v FROM kv WHERE ns=?", (ns,))}

    def commit(self) -> None:
        self.db.commit()
