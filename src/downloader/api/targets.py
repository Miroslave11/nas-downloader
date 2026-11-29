"""API cílů uložení a obecného nastavení."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from downloader.api.deps import get_db, get_manager, get_settings, get_targets, require_user
from downloader.config import Settings
from downloader.db import Database
from downloader.manager import DownloadManager
from downloader.targets import TargetError, TargetInfo, TargetStore

# všechny cesty vyžadují přihlášení (cookie nebo klíč doplňku)
router = APIRouter(prefix="/api", dependencies=[Depends(require_user)])

TargetsDep = Annotated[TargetStore, Depends(get_targets)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
DbDep = Annotated[Database, Depends(get_db)]
ManagerDep = Annotated[DownloadManager, Depends(get_manager)]

SETTING_MAX_CONCURRENT = "max_concurrent"


class TargetIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    path: str = Field(default="", max_length=500)
    is_default: bool = False


class GeneralSettings(BaseModel):
    max_concurrent: int = Field(ge=1, le=10)


def target_out(t: TargetInfo) -> dict[str, Any]:
    return {
        "id": t.id,
        "name": t.name,
        "path": t.path,
        "display_path": "/data/" + t.path if t.path else "/data",
        "is_default": t.is_default,
        "available": t.available,
        "problem": t.problem,
        "free_bytes": t.free_bytes,
    }


def _targets_response(targets: TargetStore) -> dict[str, Any]:
    return {"targets": [target_out(t) for t in targets.all()]}


@router.get("/targets")
def list_targets(targets: TargetsDep) -> dict[str, Any]:
    return _targets_response(targets)


@router.post("/targets")
def create_target(body: TargetIn, targets: TargetsDep) -> dict[str, Any]:
    try:
        targets.create(body.name, body.path, body.is_default)
    except TargetError as exc:
        raise HTTPException(status_code=422, detail=exc.message) from exc
    return _targets_response(targets)


@router.put("/targets/{target_id}")
def update_target(target_id: int, body: TargetIn, targets: TargetsDep) -> dict[str, Any]:
    try:
        targets.update(target_id, body.name, body.path, body.is_default)
    except TargetError as exc:
        status = 404 if exc.message == "Cíl neexistuje" else 422
        raise HTTPException(status_code=status, detail=exc.message) from exc
    return _targets_response(targets)


@router.delete("/targets/{target_id}")
def delete_target(target_id: int, targets: TargetsDep) -> dict[str, Any]:
    try:
        targets.delete(target_id)
    except TargetError as exc:
        raise HTTPException(status_code=404, detail=exc.message) from exc
    return _targets_response(targets)


@router.get("/folders")
def list_folders(settings: SettingsDep) -> dict[str, Any]:
    """Existující složky v /data (do 2 úrovní) – nápověda při zadávání cíle."""
    root = settings.data_dir
    found: list[str] = []

    def walk(d: Path, depth: int) -> None:
        try:
            children = sorted(p for p in d.iterdir() if p.is_dir() and not p.name.startswith("."))
        except OSError:
            return
        for c in children:
            found.append(c.relative_to(root).as_posix())
            if depth < 2 and len(found) < 200:
                walk(c, depth + 1)

    walk(root, 1)
    return {"folders": found}


def load_general(db: Database, settings: Settings) -> GeneralSettings:
    raw = db.get_setting(SETTING_MAX_CONCURRENT)
    value = int(raw) if raw and raw.isdigit() else settings.max_concurrent
    return GeneralSettings(max_concurrent=min(max(value, 1), 10))


@router.get("/settings")
def get_general(db: DbDep, settings: SettingsDep) -> dict[str, Any]:
    return load_general(db, settings).model_dump()


@router.put("/settings")
def put_general(body: GeneralSettings, db: DbDep, manager: ManagerDep) -> dict[str, Any]:
    db.set_setting(SETTING_MAX_CONCURRENT, str(body.max_concurrent))
    manager.max_concurrent = body.max_concurrent
    manager.notify()
    return body.model_dump()
