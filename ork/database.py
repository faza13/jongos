"""One SQLite connection per caller. Publish revisions only after commit."""

import os
import sqlite3
import tempfile
from contextlib import contextmanager
from pathlib import Path

from .common import need


class Database:
    def __init__(self, home=None):
        self.home = (
            Path(home or os.environ.get("ORK_HOME") or Path.home() / ".local/share/ork")
            .expanduser()
            .resolve()
        )
        need(self.home != Path.home() and self.home != Path("/"), "Gunakan folder data khusus")
        self.home.mkdir(mode=0o700, parents=True, exist_ok=True)
        need(not (self.home.stat().st_mode & 0o077), "Folder data harus privat (0700)")
        self.notify = self.home / "notify"
        self.notify.mkdir(mode=0o700, exist_ok=True)
        path = self.home / "state.sqlite3"
        self.db = sqlite3.connect(path, timeout=10, isolation_level=None)
        path.chmod(0o600)
        self.db.row_factory = sqlite3.Row
        self.sql = self.db.execute
        self.sql("PRAGMA foreign_keys=ON")

    def close(self):
        self.db.close()

    def rows(self, query, *args):
        return [dict(row) for row in self.sql(query, args)]

    def one(self, query, *args, optional=False):
        row = self.sql(query, args).fetchone()
        need(row or optional, "Data tidak ditemukan")
        return dict(row) if row else None

    @contextmanager
    def tx(self):
        self.sql("BEGIN IMMEDIATE")
        try:
            yield
            self.sql("COMMIT")
        except BaseException:
            self.db.rollback()
            raise
        try:
            with tempfile.NamedTemporaryFile(dir=self.notify, delete=False) as f:
                f.write(str(self.revision()).encode())
            os.replace(f.name, self.notify / "revision")
        except OSError:
            pass

    def revision(self):
        return self.sql("SELECT coalesce(max(id),0) FROM events").fetchone()[0]
