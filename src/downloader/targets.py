"""Cíle uložení – pojmenované složky uvnitř DATA_DIR.

Každá cílová složka obsahuje skrytou značku `.nas-downloader`. Když se síťová složka
z PC odpojí, zůstane v NAS jen prázdný přípojný bod bez značky – cíl se pak hlásí
jako nedostupný a nic se neuloží omylem na disk NAS.
"""

from __future__ import annotations

import shutil
import sqlite3
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from downloader.db import Database, TargetRow

MARKER = ".nas-downloader"
MARKER_TEXT = (
    "Tuto složku používá NAS Downloader jako cíl stahování.\n"
    "Soubor nemažte – podle něj aplikace pozná, že je složka připojená.\n"
)


class TargetError(ValueError):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(frozen=True)
class TargetInfo:
    id: int
    name: str
    path: str
    abs_path: Path
    is_default: bool
    available: bool
    problem: str | None
    free_bytes: int | None


def normalize_path(data_dir: Path, raw: str) -> str:
    """Převede zadání uživatele na cestu relativní k DATA_DIR a ověří, že z ní neuteče."""
    text = raw.strip().replace("\\", "/")
    root = PurePosixPath(data_dir.as_posix())
    if text.startswith("/data/") or text == "/data":  # uživatel zadal cestu v kontejneru
        text = text[len("/data") :]
    elif text.startswith(str(root)):
        text = text[len(str(root)) :]
    parts = [p for p in text.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        raise TargetError("Cesta nesmí obsahovat „..“")
    rel = "/".join(parts)
    resolved = (data_dir / rel).resolve()
    if not resolved.is_relative_to(data_dir.resolve()):
        raise TargetError("Cesta musí vést do složky /data")
    return rel


def check_target(abs_path: Path) -> str | None:
    """Vrátí popis problému, nebo None, když lze do cíle ukládat."""
    if not abs_path.is_dir():
        return "Složka neexistuje nebo není připojená"
    if not (abs_path / MARKER).is_file():
        return "Složka není připojená (chybí značka aplikace) – je PC zapnuté?"
    probe = abs_path / ".nasdl-write-test"
    try:
        probe.write_bytes(b"")
        probe.unlink()
    except OSError:
        return "Do složky nelze zapisovat – zkontroluj oprávnění (PUID/PGID)"
    return None


class TargetStore:
    def __init__(self, db: Database, data_dir: Path) -> None:
        self._db = db
        self._data_dir = data_dir

    def abs_path(self, t: TargetRow) -> Path:
        return self._data_dir / t.path if t.path else self._data_dir

    def info(self, t: TargetRow) -> TargetInfo:
        p = self.abs_path(t)
        problem = check_target(p)
        free: int | None = None
        if problem is None:
            try:
                free = shutil.disk_usage(p).free
            except OSError:
                free = None
        return TargetInfo(t.id, t.name, t.path, p, t.is_default, problem is None, problem, free)

    def all(self) -> list[TargetInfo]:
        return [self.info(t) for t in self._db.targets()]

    def get(self, target_id: int) -> TargetRow:
        t = self._db.target(target_id)
        if t is None:
            raise TargetError("Cíl neexistuje")
        return t

    def default(self) -> TargetRow | None:
        targets = self._db.targets()
        return next((t for t in targets if t.is_default), targets[0] if targets else None)

    def _prepare(self, name: str, path: str) -> tuple[str, str]:
        name = " ".join(name.split())
        if not name:
            raise TargetError("Zadej název cíle")
        if len(name) > 60:
            raise TargetError("Název může mít nejvýš 60 znaků")
        rel = normalize_path(self._data_dir, path)
        abs_path = self._data_dir / rel if rel else self._data_dir
        if not abs_path.is_dir():
            raise TargetError(
                f"Složka /data/{rel} neexistuje – nejdřív ji připoj v docker-compose.yml"
                if rel
                else "Složka /data neexistuje"
            )
        try:
            (abs_path / MARKER).write_text(MARKER_TEXT, encoding="utf-8")
        except OSError as exc:
            raise TargetError(f"Do složky nelze zapisovat: {exc.strerror or exc}") from exc
        return name, rel

    def create(self, name: str, path: str, is_default: bool = False) -> TargetRow:
        name, rel = self._prepare(name, path)
        first = not self._db.targets()
        try:
            return self._db.add_target(name, rel, is_default or first)
        except sqlite3.IntegrityError as exc:
            raise TargetError(f"Cíl s názvem „{name}“ už existuje") from exc

    def update(self, target_id: int, name: str, path: str, is_default: bool) -> None:
        current = self.get(target_id)
        name, rel = self._prepare(name, path)
        try:
            self._db.update_target(target_id, name, rel, is_default or current.is_default)
        except sqlite3.IntegrityError as exc:
            raise TargetError(f"Cíl s názvem „{name}“ už existuje") from exc

    def delete(self, target_id: int) -> None:
        t = self.get(target_id)
        self._db.delete_target(target_id)
        if t.is_default:
            rest = self._db.targets()
            if rest:
                r = rest[0]
                self._db.update_target(r.id, r.name, r.path, True)

    def seed(self) -> int:
        """Při prvním spuštění založí cíl pro každou podsložku /data (nebo /data samotnou)."""
        if self._db.targets():
            return 0
        try:
            subdirs = sorted(
                p.name
                for p in self._data_dir.iterdir()
                if p.is_dir() and not p.name.startswith(".")
            )
        except OSError:
            subdirs = []
        folders = subdirs or [""]
        preferred = next(
            (f for f in folders if any(k in f.lower() for k in ("staz", "stah", "download"))),
            folders[0],
        )
        created = 0
        for folder in folders:
            name = folder.replace("-", " ").replace("_", " ").strip().capitalize() or "Stažené"
            try:
                self.create(name, folder, is_default=folder == preferred)
                created += 1
            except TargetError:
                continue
        return created
