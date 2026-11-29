"""Sdílené závislosti API – přístup ke stavu aplikace."""

from __future__ import annotations

from fastapi import HTTPException, Request

from downloader.auth import COOKIE_NAME, EXTENSION_USER, AuthError, AuthService, clean_name
from downloader.config import Settings
from downloader.db import Database
from downloader.hosts import HostRegistry
from downloader.manager import DownloadManager
from downloader.targets import TargetStore


def get_db(request: Request) -> Database:
    db: Database = request.app.state.db
    return db


def get_manager(request: Request) -> DownloadManager:
    manager: DownloadManager = request.app.state.manager
    return manager


def get_targets(request: Request) -> TargetStore:
    targets: TargetStore = request.app.state.targets
    return targets


def get_registry(request: Request) -> HostRegistry:
    registry: HostRegistry = request.app.state.registry
    return registry


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_auth(request: Request) -> AuthService:
    auth: AuthService = request.app.state.auth
    return auth


def require_user(request: Request) -> str:
    """Ověří přihlášení (cookie z prohlížeče nebo klíč z doplňku) a vrátí jméno uživatele."""
    auth = get_auth(request)
    if not auth.configured:
        raise HTTPException(status_code=401, detail="Nejdřív nastav přístupový klíč")
    name = auth.verify_cookie(request.cookies.get(COOKIE_NAME))
    if name is None:
        header = request.headers.get("authorization", "")
        if header.lower().startswith("bearer ") and auth.check_key(header[7:].strip()):
            try:
                name = clean_name(request.headers.get("x-user-name"))
            except AuthError:
                name = EXTENSION_USER
    if name is None:
        raise HTTPException(status_code=401, detail="Nejsi přihlášený")
    request.state.user_name = name
    return name
