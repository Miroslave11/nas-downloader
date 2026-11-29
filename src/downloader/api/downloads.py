"""API fronty stahování: výpis, živé události, přidání, akce, stažení souboru do PC."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from downloader.api.deps import (
    get_db,
    get_manager,
    get_registry,
    get_settings,
    get_targets,
    require_user,
)
from downloader.config import Settings
from downloader.db import Database
from downloader.hosts import HostRegistry
from downloader.manager import ActionError, DownloadManager, NotFoundError
from downloader.models import ACTIVE_STATUSES, Download, Status
from downloader.targets import TargetError, TargetStore

# všechny cesty vyžadují přihlášení (cookie nebo klíč doplňku)
router = APIRouter(prefix="/api", dependencies=[Depends(require_user)])

#: pořadí ve frontě: běžící nahoře, hotové dole
STATUS_ORDER = {
    Status.DOWNLOADING: 0,
    Status.RESOLVING: 1,
    Status.PAUSED: 2,
    Status.QUEUED: 3,
    Status.FAILED: 4,
    Status.COMPLETED: 5,
    Status.CANCELED: 6,
}


class AddRequest(BaseModel):
    urls: list[str] = Field(min_length=1, max_length=200)
    user: str | None = Field(default=None, max_length=50)
    target_id: int | None = None


def download_out(
    d: Download,
    manager: DownloadManager,
    registry: HostRegistry,
    target_names: dict[int, str],
) -> dict[str, Any]:
    plugin = registry.by_name(d.host)
    speed = manager.speed(d.id) if d.status == Status.DOWNLOADING else None
    progress = (
        round(min(d.size_done / d.size_total, 1.0) * 100, 1)
        if d.size_total
        else (100.0 if d.status == Status.COMPLETED else None)
    )
    eta = (
        round((d.size_total - d.size_done) / speed)
        if speed and speed > 0 and d.size_total
        else None
    )
    folder = Path(d.target_dir).name or d.target_dir
    return {
        "id": d.id,
        "url": d.url,
        "host": d.host,
        "host_label": plugin.label if plugin else d.host,
        "status": d.status.value,
        "filename": d.filename,
        "size_total": d.size_total,
        "size_done": d.size_done,
        "progress": progress,
        "speed": round(speed) if speed is not None else None,
        "eta_seconds": eta,
        "error": d.error,
        "attempts": d.attempts,
        "user": d.user_name,
        "target": d.target_dir,
        "target_id": d.target_id,
        "target_name": target_names.get(d.target_id or -1, folder),
        "created_at": d.created_at,
        "finished_at": d.finished_at,
    }


#: hotová a zrušená stahování zmizí z Fronty po této době (zůstanou v Historii)
QUEUE_KEEP_FINISHED = timedelta(hours=24)


def _visible_in_queue(d: Download, cutoff: str) -> bool:
    if d.status in (Status.COMPLETED, Status.CANCELED):
        return (d.finished_at or d.created_at) >= cutoff
    return True


def build_snapshot(
    db: Database, manager: DownloadManager, registry: HostRegistry
) -> dict[str, Any]:
    names = {t.id: t.name for t in db.targets()}
    cutoff = (datetime.now(UTC) - QUEUE_KEEP_FINISHED).isoformat(timespec="seconds")
    visible = [d for d in db.all() if _visible_in_queue(d, cutoff)]
    items = sorted(visible, key=lambda d: (STATUS_ORDER[d.status], d.id))
    out = [download_out(d, manager, registry, names) for d in items]
    return {
        "items": out,
        "active": sum(1 for d in items if d.status in ACTIVE_STATUSES),
        "max_concurrent": manager.max_concurrent,
        "total_speed": sum(i["speed"] or 0 for i in out),
    }


async def event_stream(
    make_snapshot: Callable[[], dict[str, Any]],
    is_disconnected: Callable[[], Awaitable[bool]],
    *,
    interval: float = 0.5,
    heartbeat: float = 15.0,
    max_events: int | None = None,
) -> AsyncIterator[str]:
    """Posílá snímek fronty jen při změně; jinak občas komentář, aby spojení nezaniklo."""
    last = ""
    sent = 0
    idle = 0.0
    while not await is_disconnected():
        data = json.dumps(make_snapshot(), ensure_ascii=False, separators=(",", ":"))
        if data != last:
            last = data
            idle = 0.0
            yield f"event: downloads\ndata: {data}\n\n"
            sent += 1
            if max_events is not None and sent >= max_events:
                return
        elif idle >= heartbeat:
            idle = 0.0
            yield ": ping\n\n"
        await asyncio.sleep(interval)
        idle += interval


DbDep = Annotated[Database, Depends(get_db)]
ManagerDep = Annotated[DownloadManager, Depends(get_manager)]
RegistryDep = Annotated[HostRegistry, Depends(get_registry)]
TargetsDep = Annotated[TargetStore, Depends(get_targets)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.get("/downloads")
def list_downloads(db: DbDep, manager: ManagerDep, registry: RegistryDep) -> dict[str, Any]:
    return build_snapshot(db, manager, registry)


@router.get("/events")
async def events(
    request: Request, db: DbDep, manager: ManagerDep, registry: RegistryDep
) -> StreamingResponse:
    """Server-Sent Events: stav fronty při každé změně (nejvýš 2× za sekundu)."""
    return StreamingResponse(
        event_stream(lambda: build_snapshot(db, manager, registry), request.is_disconnected),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/downloads")
def add_downloads(
    body: AddRequest,
    request: Request,
    db: DbDep,
    manager: ManagerDep,
    registry: RegistryDep,
    targets: TargetsDep,
) -> dict[str, Any]:
    try:
        target = targets.get(body.target_id) if body.target_id else targets.default()
    except TargetError as exc:
        raise HTTPException(status_code=422, detail=exc.message) from exc
    if target is None:
        raise HTTPException(status_code=409, detail="Není nastavený žádný cíl uložení")
    user = getattr(request.state, "user_name", None) or body.user or None
    result = manager.add(body.urls, user, targets.abs_path(target), target.id)
    names = {t.id: t.name for t in db.targets()}
    return {
        "added": [download_out(d, manager, registry, names) for d in result.added],
        "rejected": [{"url": u, "reason": r} for u, r in result.rejected],
    }


async def _run_action(
    coro: Awaitable[Any], db: Database, manager: DownloadManager, registry: HostRegistry
) -> dict[str, Any]:
    try:
        await coro
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=exc.message) from exc
    except ActionError as exc:
        raise HTTPException(status_code=409, detail=exc.message) from exc
    return build_snapshot(db, manager, registry)


@router.post("/downloads/pause-all")
async def pause_all(db: DbDep, manager: ManagerDep, registry: RegistryDep) -> dict[str, Any]:
    return await _run_action(manager.pause_all(), db, manager, registry)


@router.post("/downloads/resume-all")
async def resume_all(db: DbDep, manager: ManagerDep, registry: RegistryDep) -> dict[str, Any]:
    return await _run_action(manager.resume_all(), db, manager, registry)


@router.post("/downloads/{download_id}/{action}")
async def download_action(
    download_id: int, action: str, db: DbDep, manager: ManagerDep, registry: RegistryDep
) -> dict[str, Any]:
    actions = {
        "pause": manager.pause,
        "resume": manager.resume,
        "cancel": manager.cancel,
        "retry": manager.retry,
    }
    if action not in actions:
        raise HTTPException(status_code=404, detail="Neznámá akce")
    return await _run_action(actions[action](download_id), db, manager, registry)


@router.delete("/downloads/{download_id}")
async def remove_download(
    download_id: int, db: DbDep, manager: ManagerDep, registry: RegistryDep
) -> dict[str, Any]:
    return await _run_action(manager.remove(download_id), db, manager, registry)


@router.get("/downloads/{download_id}/file")
def download_file(download_id: int, db: DbDep, settings: SettingsDep) -> FileResponse:
    """Pošle hotový soubor do prohlížeče („Stáhnout do tohoto PC“)."""
    d = db.get(download_id)
    if d is None or d.status != Status.COMPLETED or not d.filename:
        raise HTTPException(status_code=404, detail="Soubor není k dispozici")
    path = (Path(d.target_dir) / d.filename).resolve()
    if not path.is_relative_to(settings.data_dir.resolve()) or not path.is_file():
        raise HTTPException(
            status_code=404, detail="Soubor už na NAS není (byl přesunut nebo smazán)"
        )
    return FileResponse(path, filename=d.filename, media_type="application/octet-stream")
