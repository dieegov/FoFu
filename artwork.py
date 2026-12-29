import sqlite3
import time
from contextlib import closing
from threading import Lock


class Artwork:
    def __init__(self, directory, fetch, limit=128 * 1024 * 1024, lifetime=7 * 86400):
        self.path = directory / "artwork.sqlite"
        self.fetch = fetch
        self.limit = limit
        self.lifetime = lifetime
        self.lock = Lock()
        self.slots = [Lock() for _ in range(64)]
        self.generation = 0

    def connect(self):
        db = sqlite3.connect(self.path, timeout=1)
        db.execute(
            "CREATE TABLE IF NOT EXISTS artwork (id TEXT PRIMARY KEY, mime TEXT, data BLOB, created INTEGER, used INTEGER)"
        )
        return db

    def cache_clear(self):
        with self.lock:
            self.generation += 1
            with closing(self.connect()) as db, db:
                db.execute("DELETE FROM artwork")

    def __call__(self, key):
        with self.slots[hash(key) % len(self.slots)]:
            now = int(time.time())
            try:
                with self.lock, closing(self.connect()) as db, db:
                    generation = self.generation
                    row = db.execute(
                        "SELECT data,mime,created,used FROM artwork WHERE id=?", (key,)
                    ).fetchone()
                    if row and now - row[2] < self.lifetime:
                        if now - row[3] > 3600:
                            db.execute(
                                "UPDATE artwork SET used=? WHERE id=?", (now, key)
                            )
                        return row[:2]
            except sqlite3.Error:
                return self.fetch(key)
            try:
                data, mime = self.fetch(key)
            except Exception:
                if (
                    row
                    and generation == self.generation
                    and now - row[2] < 2 * self.lifetime
                ):
                    return row[:2]
                raise
            if len(data) <= min(4 * 1024 * 1024, self.limit):
                try:
                    with self.lock, closing(self.connect()) as db, db:
                        if generation == self.generation:
                            db.execute(
                                "INSERT OR REPLACE INTO artwork VALUES(?,?,?,?,?)",
                                (key, mime, data, now, now),
                            )
                            size = db.execute(
                                "SELECT SUM(length(data)) FROM artwork"
                            ).fetchone()[0]
                            if size > self.limit:
                                for item, length in db.execute(
                                    "SELECT id,length(data) FROM artwork ORDER BY used,rowid"
                                ).fetchall():
                                    db.execute(
                                        "DELETE FROM artwork WHERE id=?", (item,)
                                    )
                                    size -= length
                                    if size <= self.limit * 0.92:
                                        break
                except sqlite3.Error:
                    pass
            return data, mime
