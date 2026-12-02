import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from uuid import uuid4

from .config import DATA


@contextmanager
def connection():
    db = sqlite3.connect(DATA / "reelcraft.sqlite")
    try:
        with db:
            yield db
    finally:
        db.close()


with connection() as db:
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("""CREATE TABLE IF NOT EXISTS document (
        kind TEXT, id TEXT, body TEXT NOT NULL, PRIMARY KEY(kind, id))""")


def put(kind, data, key=None):
    key = key or uuid4().hex
    value = {**data, "id": key, "updated": datetime.now(timezone.utc).isoformat()}
    with connection() as db:
        db.execute("INSERT OR REPLACE INTO document VALUES (?, ?, ?)", (kind, key, json.dumps(value)))
    return value


def get(kind, key):
    with connection() as db:
        row = db.execute("SELECT body FROM document WHERE kind=? AND id=?", (kind, key)).fetchone()
    if row is None:
        raise KeyError(f"{kind.title()} not found")
    return json.loads(row[0])


def all_of(kind):
    with connection() as db:
        rows = db.execute("SELECT body FROM document WHERE kind=? ORDER BY rowid DESC", (kind,)).fetchall()
    return [json.loads(row[0]) for row in rows]


def delete(kind, key):
    with connection() as db:
        db.execute("DELETE FROM document WHERE kind=? AND id=?", (kind, key))
