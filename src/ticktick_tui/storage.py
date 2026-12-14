from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from pathlib import Path

from platformdirs import user_data_path


def cache_path(token: str) -> Path:
    # Isolate accounts and token rotations without writing the token to disk.
    identity = hashlib.sha256(token.encode()).hexdigest()[:24]
    return user_data_path("ticktick-terminal", appauthor=False) / f"{identity}.sqlite3"


class Store:
    def __init__(self, path: Path | None = None):
        if path:
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
            os.close(fd)
            if os.name != "nt":
                # mkdir(mode=...) is subject to umask and does not tighten an
                # existing directory; enforce both explicitly on POSIX.
                path.parent.chmod(0o700)
                path.chmod(0o600)
        self.db = sqlite3.connect(str(path) if path else ":memory:")
        self.db.execute("CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT NOT NULL)")

    def get(self, key, default=None):
        row = self.db.execute("SELECT value FROM state WHERE key = ?", (key,)).fetchone()
        if not row:
            return default
        try:
            return json.loads(row[0])
        except (ValueError, TypeError):
            # A corrupt cache row must not brick startup: drop it and let the
            # caller fall back to its default (an empty snapshot that re-syncs).
            try:
                with self.db:
                    self.db.execute("DELETE FROM state WHERE key = ?", (key,))
            except sqlite3.Error:
                pass
            return default

    def put(self, key, value):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO state VALUES (?, ?)",
                            (key, json.dumps(value, ensure_ascii=False)))

    def close(self):
        self.db.close()

