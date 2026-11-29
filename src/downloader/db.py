"""Úložiště fronty v SQLite (soubor v CONFIG_DIR)."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from downloader.models import ACTIVE_STATUSES, Download, Status

MIGRATIONS: list[str] = [
    # verze 1
    """
    CREATE TABLE downloads (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        url         TEXT    NOT NULL,
        host        TEXT    NOT NULL,
        status      TEXT    NOT NULL,
        target_dir  TEXT    NOT NULL,
        filename    TEXT,
        size_total  INTEGER,
        size_done   INTEGER NOT NULL DEFAULT 0,
        error       TEXT,
        attempts    INTEGER NOT NULL DEFAULT 0,
        user_name   TEXT,
        created_at  TEXT    NOT NULL,
        started_at  TEXT,
        finished_at TEXT
    );
    CREATE INDEX idx_downloads_status ON downloads(status);
    """,
    # verze 2 – cíle uložení a nastavení
    """
    CREATE TABLE targets (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        name        TEXT    NOT NULL UNIQUE,
        path        TEXT    NOT NULL,
        is_default  INTEGER NOT NULL DEFAULT 0,
        created_at  TEXT    NOT NULL
    );
    CREATE TABLE settings (
        key   TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    ALTER TABLE downloads ADD COLUMN target_id INTEGER;
    """,
]

_UPDATABLE = frozenset(
    {
        "status",
        "filename",
        "size_total",
        "size_done",
        "error",
        "attempts",
        "started_at",
        "finished_at",
        "target_dir",
        "target_id",
    }
)


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass(frozen=True)
class TargetRow:
    id: int
    name: str
    path: str  # relativně k DATA_DIR, "" = kořen
    is_default: bool
    created_at: str


def _row_to_target(row: sqlite3.Row) -> TargetRow:
    data = dict(row)
    data["is_default"] = bool(data["is_default"])
    return TargetRow(**data)


def _row_to_download(row: sqlite3.Row) -> Download:
    data = dict(row)
    data["status"] = Status(data["status"])
    return Download(**data)


class Database:
    """Tenká vrstva nad sqlite3. Bezpečná pro použití z více vláken (zámek)."""

    def __init__(self, path: Path | str) -> None:
        if isinstance(path, Path):
            path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._migrate()

    def _migrate(self) -> None:
        with self._lock:
            version: int = self._conn.execute("PRAGMA user_version").fetchone()[0]
            for i, script in enumerate(MIGRATIONS[version:], start=version + 1):
                self._conn.executescript(f"BEGIN;{script};PRAGMA user_version={i};COMMIT;")

    @property
    def schema_version(self) -> int:
        with self._lock:
            return int(self._conn.execute("PRAGMA user_version").fetchone()[0])

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # --- zápis -----------------------------------------------------------------

    def add(
        self,
        url: str,
        host: str,
        target_dir: str,
        user_name: str | None,
        target_id: int | None = None,
    ) -> Download:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO downloads"
                " (url, host, status, target_dir, user_name, created_at, target_id)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (url, host, Status.QUEUED.value, target_dir, user_name, now_iso(), target_id),
            )
            new_id = cur.lastrowid
        item = self.get(new_id) if new_id is not None else None
        if item is None:
            raise RuntimeError("Záznam se nepodařilo uložit")
        return item

    def update(self, download_id: int, **fields: Any) -> None:
        unknown = set(fields) - _UPDATABLE
        if unknown:
            raise ValueError(f"Neznámé sloupce: {sorted(unknown)}")
        if not fields:
            return
        values = [v.value if isinstance(v, Status) else v for v in fields.values()]
        assignments = ", ".join(f"{k} = ?" for k in fields)
        with self._lock:
            self._conn.execute(
                f"UPDATE downloads SET {assignments} WHERE id = ?",  # noqa: S608 – klíče z whitelistu
                (*values, download_id),
            )

    def delete(self, download_id: int) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM downloads WHERE id = ?", (download_id,))

    def reset_interrupted(self) -> int:
        """Po restartu vrátí rozpracované položky do fronty (soubor .part zůstává)."""
        placeholders = ",".join("?" for _ in ACTIVE_STATUSES)
        with self._lock:
            cur = self._conn.execute(
                f"UPDATE downloads SET status = ? WHERE status IN ({placeholders})",  # noqa: S608
                (Status.QUEUED.value, *(s.value for s in ACTIVE_STATUSES)),
            )
            return cur.rowcount

    # --- čtení -----------------------------------------------------------------

    def get(self, download_id: int) -> Download | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM downloads WHERE id = ?", (download_id,)
            ).fetchone()
        return _row_to_download(row) if row else None

    def all(self) -> list[Download]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM downloads ORDER BY id").fetchall()
        return [_row_to_download(r) for r in rows]

    def history(
        self,
        *,
        query: str = "",
        user: str | None = None,
        statuses: Iterable[Status] = (Status.COMPLETED, Status.FAILED, Status.CANCELED),
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Download], int]:
        """Dokončená / neúspěšná / zrušená stahování, nejnovější první."""
        status_list = [s.value for s in statuses]
        if not status_list:
            return [], 0
        where = [f"status IN ({','.join('?' for _ in status_list)})"]
        params: list[Any] = list(status_list)
        if query:
            escaped = query.replace("!", "!!").replace("%", "!%").replace("_", "!_")
            where.append("(filename LIKE ? ESCAPE '!' OR url LIKE ? ESCAPE '!')")
            params += [f"%{escaped}%", f"%{escaped}%"]
        if user:
            where.append("user_name = ?")
            params.append(user)
        sql_where = " AND ".join(where)
        with self._lock:
            total = int(
                self._conn.execute(
                    f"SELECT COUNT(*) FROM downloads WHERE {sql_where}",  # noqa: S608
                    params,
                ).fetchone()[0]
            )
            rows = self._conn.execute(
                f"SELECT * FROM downloads WHERE {sql_where}"  # noqa: S608
                " ORDER BY COALESCE(finished_at, created_at) DESC, id DESC LIMIT ? OFFSET ?",
                [*params, limit, offset],
            ).fetchall()
        return [_row_to_download(r) for r in rows], total

    def user_names(self) -> list[str]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT DISTINCT user_name FROM downloads WHERE user_name IS NOT NULL"
                " ORDER BY user_name COLLATE NOCASE"
            ).fetchall()
        return [str(r[0]) for r in rows]

    def queued(self, exclude: Iterable[int] = ()) -> list[Download]:
        """Položky čekající ve frontě v pořadí přidání."""
        skip = set(exclude)
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM downloads WHERE status = ? ORDER BY id", (Status.QUEUED.value,)
            ).fetchall()
        return [d for d in map(_row_to_download, rows) if d.id not in skip]

    # --- cíle uložení ----------------------------------------------------------

    def targets(self) -> list[TargetRow]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM targets ORDER BY name COLLATE NOCASE"
            ).fetchall()
        return [_row_to_target(r) for r in rows]

    def target(self, target_id: int) -> TargetRow | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM targets WHERE id = ?", (target_id,)).fetchone()
        return _row_to_target(row) if row else None

    def add_target(self, name: str, path: str, is_default: bool) -> TargetRow:
        with self._lock:
            self._conn.execute("BEGIN")
            try:
                if is_default:
                    self._conn.execute("UPDATE targets SET is_default = 0")
                cur = self._conn.execute(
                    "INSERT INTO targets (name, path, is_default, created_at) VALUES (?, ?, ?, ?)",
                    (name, path, int(is_default), now_iso()),
                )
                self._conn.execute("COMMIT")
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
        new_id = cur.lastrowid
        t = self.target(new_id) if new_id is not None else None
        if t is None:
            raise RuntimeError("Cíl se nepodařilo uložit")
        return t

    def update_target(self, target_id: int, name: str, path: str, is_default: bool) -> None:
        with self._lock:
            self._conn.execute("BEGIN")
            try:
                if is_default:
                    self._conn.execute("UPDATE targets SET is_default = 0")
                self._conn.execute(
                    "UPDATE targets SET name = ?, path = ?, is_default = ? WHERE id = ?",
                    (name, path, int(is_default), target_id),
                )
                self._conn.execute("COMMIT")
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise

    def delete_target(self, target_id: int) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM targets WHERE id = ?", (target_id,))

    # --- nastavení -------------------------------------------------------------

    def get_setting(self, key: str) -> str | None:
        with self._lock:
            row = self._conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return str(row[0]) if row else None

    def set_setting(self, key: str, value: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?)"
                " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )

    def delete_setting(self, key: str) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM settings WHERE key = ?", (key,))
