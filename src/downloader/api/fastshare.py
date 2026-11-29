"""API účtu Fastshare: uložení přihlašovacích údajů a ověření stavu účtu."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from downloader.api.deps import require_user
from downloader.hosts.base import DownloadError
from downloader.hosts.fastshare import FastsharePlugin
from downloader.secrets_store import SecretStore

router = APIRouter(prefix="/api/fastshare", dependencies=[Depends(require_user)])

LOGIN_KEY = "fastshare_login"
PASSWORD_KEY = "fastshare_password"  # noqa: S105 – název klíče, ne heslo


def get_secrets(request: Request) -> SecretStore:
    store: SecretStore = request.app.state.secrets
    return store


def get_plugin(request: Request) -> FastsharePlugin:
    plugin = request.app.state.registry.by_name("fastshare")
    assert isinstance(plugin, FastsharePlugin)  # noqa: S101
    return plugin


SecretsDep = Annotated[SecretStore, Depends(get_secrets)]
PluginDep = Annotated[FastsharePlugin, Depends(get_plugin)]


class AccountIn(BaseModel):
    login: str = Field(min_length=3, max_length=200)
    password: str | None = Field(default=None, max_length=200)


def _status(secrets: SecretStore) -> dict[str, Any]:
    login = secrets.get(LOGIN_KEY)
    return {
        "configured": bool(login and secrets.get(PASSWORD_KEY)),
        "login": login,
        "has_password": bool(secrets.get(PASSWORD_KEY)),
    }


@router.get("")
def get_account(secrets: SecretsDep) -> dict[str, Any]:
    return _status(secrets)


@router.put("")
def put_account(body: AccountIn, secrets: SecretsDep, plugin: PluginDep) -> dict[str, Any]:
    secrets.set(LOGIN_KEY, body.login.strip())
    if body.password:
        secrets.set(PASSWORD_KEY, body.password)
    elif not secrets.get(PASSWORD_KEY):
        raise HTTPException(status_code=422, detail="Zadej heslo k účtu Fastshare")
    plugin.forget_session()
    return _status(secrets)


@router.delete("")
def delete_account(secrets: SecretsDep, plugin: PluginDep) -> dict[str, Any]:
    secrets.delete(LOGIN_KEY, PASSWORD_KEY)
    plugin.forget_session()
    return _status(secrets)


@router.post("/check")
async def check_account(request: Request, secrets: SecretsDep, plugin: PluginDep) -> dict[str, Any]:
    if not _status(secrets)["configured"]:
        raise HTTPException(status_code=409, detail="Nejdřív zadej e-mail a heslo k Fastshare")
    try:
        async with request.app.state.client_factory() as client:
            info = await plugin.account(client)
    except DownloadError as exc:
        raise HTTPException(status_code=502, detail=exc.message) from exc
    except Exception as exc:  # síťové chyby apod.
        raise HTTPException(
            status_code=502, detail=f"Fastshare se nepodařilo kontaktovat ({type(exc).__name__})"
        ) from exc
    return {
        **_status(secrets),
        "premium": info.premium,
        "unlimited": info.unlimited,
        "credit_bytes": info.credit_bytes,
        "valid_until": info.valid_until.isoformat() if info.valid_until else None,
        "checked_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
