"""API historie: dokončená, neúspěšná a zrušená stahování s hledáním a stránkováním."""

from __future__ import annotations

import math
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from downloader.api.deps import get_db, get_manager, get_registry, get_targets, require_user
from downloader.api.downloads import download_out
from downloader.db import Database
from downloader.hosts import HostRegistry
from downloader.manager import DownloadManager
from downloader.models import Status
from downloader.targets import TargetError, TargetStore

router = APIRouter(prefix="/api", dependencies=[Depends(require_user)])

DbDep = Annotated[Database, Depends(get_db)]
ManagerDep = Annotated[DownloadManager, Depends(get_manager)]
RegistryDep = Annotated[HostRegistry, Depends(get_registry)]
TargetsDep = Annotated[TargetStore, Depends(get_targets)]

FINISHED = {
    "all": (Status.COMPLETED, Status.FAILED, Status.CANCELED),
    "completed": (Status.COMPLETED,),
    "failed": (Status.FAILED,),
    "canceled": (Status.CANCELED,),
}


@router.get("/history")
def history(
    db: DbDep,
    manager: ManagerDep,
    registry: RegistryDep,
    q: Annotated[str, Query(max_length=200)] = "",
    user: Annotated[str | None, Query(max_length=40)] = None,
    status: Literal["all", "completed", "failed", "canceled"] = "all",
    page: Annotated[int, Query(ge=1)] = 1,
    per_page: Annotated[int, Query(ge=5, le=100)] = 20,
) -> dict[str, Any]:
    items, total = db.history(
        query=q.strip(),
        user=user or None,
        statuses=FINISHED[status],
        limit=per_page,
        offset=(page - 1) * per_page,
    )
    names = {t.id: t.name for t in db.targets()}
    return {
        "items": [download_out(d, manager, registry, names) for d in items],
        "total": total,
        "page": page,
        "pages": max(1, math.ceil(total / per_page)),
        "per_page": per_page,
        "users": db.user_names(),
    }


@router.post("/history/{download_id}/redownload")
def redownload(
    download_id: int,
    request: Request,
    db: DbDep,
    manager: ManagerDep,
    registry: RegistryDep,
    targets: TargetsDep,
) -> dict[str, Any]:
    """Přidá do fronty nové stažení stejného odkazu (do stejného cíle, pokud ještě existuje)."""
    old = db.get(download_id)
    if old is None:
        raise HTTPException(status_code=404, detail="Záznam neexistuje")
    target = None
    if old.target_id is not None:
        try:
            target = targets.get(old.target_id)
        except TargetError:
            target = None
    target = target or targets.default()
    if target is None:
        raise HTTPException(status_code=409, detail="Není nastavený žádný cíl uložení")
    user = getattr(request.state, "user_name", None)
    result = manager.add([old.url], user, targets.abs_path(target), target.id)
    if not result.added:
        reason = result.rejected[0][1] if result.rejected else "Odkaz nelze přidat"
        raise HTTPException(status_code=422, detail=reason)
    names = {t.id: t.name for t in db.targets()}
    return {"added": [download_out(d, manager, registry, names) for d in result.added]}
