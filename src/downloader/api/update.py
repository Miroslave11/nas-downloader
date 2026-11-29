"""API automatických aktualizací a changelogu."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from downloader.api.deps import get_settings, require_user
from downloader.config import Settings
from downloader.update import UpdateError, UpdateService

router = APIRouter(prefix="/api")


def get_updates(request: Request) -> UpdateService:
    svc: UpdateService = request.app.state.updates
    return svc


UpdatesDep = Annotated[UpdateService, Depends(get_updates)]
UserDep = Depends(require_user)


class UpdateSettingsIn(BaseModel):
    auto: bool | None = None
    registry_user: str | None = Field(default=None, max_length=39)
    registry_token: str | None = Field(default=None, max_length=255)


def _http(exc: UpdateError) -> HTTPException:
    return HTTPException(status_code=409, detail=exc.message)


@router.get("/update", dependencies=[UserDep])
def status(updates: UpdatesDep) -> dict[str, Any]:
    return updates.snapshot()


@router.post("/update/check", dependencies=[UserDep])
async def check(updates: UpdatesDep) -> dict[str, Any]:
    try:
        await updates.check()
    except UpdateError as exc:
        raise _http(exc) from exc
    return updates.snapshot()


@router.post("/update/install", dependencies=[UserDep])
def install(updates: UpdatesDep) -> dict[str, Any]:
    try:
        updates.install()
    except UpdateError as exc:
        raise _http(exc) from exc
    return updates.snapshot()


@router.post("/update/ack", dependencies=[UserDep])
def ack(updates: UpdatesDep) -> dict[str, Any]:
    updates.acknowledge()
    return updates.snapshot()


@router.put("/update/settings", dependencies=[UserDep])
def put_settings(body: UpdateSettingsIn, updates: UpdatesDep) -> dict[str, Any]:
    try:
        updates.set_registry(
            body.registry_user.strip() if body.registry_user is not None else None,
            body.registry_token.strip() if body.registry_token else None,
        )
    except UpdateError as exc:
        raise HTTPException(status_code=422, detail=exc.message) from exc
    if body.auto is not None:
        updates.set_auto(body.auto)
    return updates.snapshot()


@router.get("/changelog", response_class=PlainTextResponse)
def changelog(settings: Annotated[Settings, Depends(get_settings)]) -> str:
    try:
        return settings.changelog_file.read_text(encoding="utf-8")
    except OSError as exc:
        raise HTTPException(status_code=404, detail="Changelog není k dispozici") from exc
