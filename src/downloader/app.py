"""Webová aplikace (FastAPI): sestavení API, životní cyklus a statické webové rozhraní."""

from __future__ import annotations

import contextlib
import logging
import tempfile
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles

from downloader import __version__
from downloader.api import ai as ai_api
from downloader.api import auth as auth_api
from downloader.api import downloads as downloads_api
from downloader.api import extension as extension_api
from downloader.api import fastshare as fastshare_api
from downloader.api import history as history_api
from downloader.api import links as links_api
from downloader.api import targets as targets_api
from downloader.api import update as update_api
from downloader.api.downloads import event_stream
from downloader.auth import AuthService
from downloader.config import Settings
from downloader.db import Database
from downloader.hosts import default_registry
from downloader.links.ai import ClaudeRunner
from downloader.links.config import SECRET_TOKEN
from downloader.manager import DownloadManager, default_client_factory
from downloader.secrets_store import SecretStore
from downloader.targets import TargetStore, check_target
from downloader.update import UpdateService, count_active

__all__ = ["create_app", "event_stream", "is_writable"]

log = logging.getLogger("downloader")

WEB_DIR = Path(__file__).parent / "web"
DB_FILENAME = "downloader.db"


def is_writable(directory: Path, *, create: bool = True) -> bool:
    """Zjistí, zda lze do složky skutečně zapisovat (zkušební soubor)."""
    try:
        if create:
            directory.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=directory, prefix=".write-test-"):
            pass
    except OSError:
        return False
    return True


def create_app(
    settings: Settings, *, update_options: dict[str, Any] | None = None, **manager_options: Any
) -> FastAPI:
    """`manager_options` a `update_options` slouží testům (vlastní HTTP klient, krátké pauzy)."""
    secrets = SecretStore(settings.config_dir / "secrets.json")

    def fastshare_credentials() -> tuple[str, str] | None:
        login = secrets.get(fastshare_api.LOGIN_KEY)
        password = secrets.get(fastshare_api.PASSWORD_KEY)
        return (login, password) if login and password else None

    registry = default_registry(fastshare_credentials)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        log.info("NAS Downloader %s startuje (režim %s)", __version__, settings.env)
        if not is_writable(settings.config_dir):
            log.error(
                "CONFIG_DIR=%s není zapisovatelná – zkontroluj oprávnění a PUID/PGID",
                settings.config_dir,
            )
        with contextlib.suppress(OSError):  # na NAS ji vytvoří Docker při připojení podsložek
            settings.data_dir.mkdir(parents=True, exist_ok=True)
        db = Database(settings.config_dir / DB_FILENAME)
        targets = TargetStore(db, settings.data_dir)
        if created := targets.seed():
            log.info("Založeno %d výchozích cílů uložení podle složek v /data", created)
        if not data_writable(targets):
            log.error("Do výchozího cíle uložení nelze zapisovat – zkontroluj PUID/PGID")
        general = targets_api.load_general(db, settings)
        options: dict[str, Any] = {"target_check": check_target}
        options.update(manager_options)
        manager = DownloadManager(
            db,
            registry,
            max_concurrent=general.max_concurrent,
            max_attempts=settings.max_attempts,
            **options,
        )
        app.state.db = db
        app.state.auth = AuthService(db)
        app.state.targets = targets
        app.state.manager = manager
        upd_opts: dict[str, Any] = {
            "enabled": not settings.is_dev,
            "client_factory": app.state.client_factory,
        }
        upd_opts.update(update_options or {})
        updates = UpdateService(config_dir=settings.config_dir, db=db, secrets=secrets, **upd_opts)
        app.state.updates = updates
        await manager.start()
        updates.start(lambda: count_active(db))
        try:
            yield
        finally:
            await updates.stop()
            await manager.stop()
            db.close()
            log.info("NAS Downloader se ukončil")

    app = FastAPI(
        title="NAS Downloader",
        version=__version__,
        lifespan=lifespan,
        docs_url="/api/docs" if settings.is_dev else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if settings.is_dev else None,
    )
    app.state.settings = settings
    app.state.registry = registry
    app.state.secrets = secrets
    app.state.claude = manager_options.pop("claude_runner", None) or ClaudeRunner(
        config_dir=settings.config_dir / "claude",
        token=lambda: secrets.get(SECRET_TOKEN),
    )
    app.state.client_factory = manager_options.get("client_factory", default_client_factory)

    def data_writable(targets: TargetStore | None) -> bool:
        # Na Synology patří samotná /data rootovi (připojené jsou jen podsložky), proto se
        # kontroluje výchozí cíl, kam se opravdu ukládá – ne /data.
        default = targets.default() if targets else None
        if default is None:
            return is_writable(settings.data_dir)
        return is_writable(targets.abs_path(default), create=False)  # type: ignore[union-attr]

    @app.get("/api/health")
    def health(request: Request) -> dict[str, Any]:
        targets: TargetStore | None = getattr(request.app.state, "targets", None)
        checks = {
            "config_writable": is_writable(settings.config_dir),
            "data_writable": data_writable(targets),
        }
        default = targets.default() if targets else None
        return {
            "status": "ok" if all(checks.values()) else "degraded",
            "version": __version__,
            "env": settings.env,
            "checks": checks,
            "default_target": default.name if default else None,
        }

    app.include_router(auth_api.router)
    app.include_router(downloads_api.router)
    app.include_router(fastshare_api.router)
    app.include_router(extension_api.router)
    app.include_router(update_api.router)
    app.include_router(history_api.router)
    app.include_router(links_api.router)
    app.include_router(ai_api.router)
    app.include_router(targets_api.router)
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
    return app
