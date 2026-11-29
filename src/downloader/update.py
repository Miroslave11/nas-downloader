"""Automatické aktualizace – stavový automat na straně aplikace.

```
 disabled (vývoj)
 idle ─► checking ─► up_to_date
             │
             └─► available ─► downloading ─► installing ─► (restart) ─► done
                     │             │              │
                     └─────────────┴──────────────┴──► error
```

Aplikace jen zjišťuje novou verzi (tagy obrazu v registru ghcr.io) a zapíše žádost
`request.env`. Samotnou výměnu kontejneru udělá pomocný kontejner `updater`
(viz updater/updater.sh), který hlásí průběh do `status.env`.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import time
from collections.abc import Callable
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

import httpx2

from downloader import __version__
from downloader.db import Database
from downloader.models import ACTIVE_STATUSES
from downloader.secrets_store import SecretStore

log = logging.getLogger("downloader.update")

UPDATER_SCRIPT = Path(__file__).parent / "updater" / "updater.sh"
SETTING_AUTO = "auto_update"
REGISTRY_USER = "registry_user"
REGISTRY_TOKEN = "registry_token"  # noqa: S105 – název klíče

SEMVER = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
USER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
TOKEN_RE = re.compile(r"^[A-Za-z0-9_]{20,255}$")
IMAGE_RE = re.compile(r"^ghcr\.io/([a-z0-9._-]+/[a-z0-9._-]+)(?::[\w.-]+)?$")

UPDATER_ALIVE_SECONDS = 120


class Phase(StrEnum):
    DISABLED = "disabled"
    IDLE = "idle"
    CHECKING = "checking"
    UP_TO_DATE = "up_to_date"
    AVAILABLE = "available"
    DOWNLOADING = "downloading"
    INSTALLING = "installing"
    DONE = "done"
    ERROR = "error"


class UpdateError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def parse_version(v: str) -> tuple[int, int, int] | None:
    m = SEMVER.match(v.strip().removeprefix("v"))
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def newest(tags: list[str]) -> str | None:
    versions = [(p, t) for t in tags if (p := parse_version(t))]
    return ".".join(map(str, max(versions)[0])) if versions else None


def read_env_file(path: Path) -> dict[str, str]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return {}
    out: dict[str, str] = {}
    for line in lines:
        if "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip().strip("'\"")
    return out


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class UpdateService:
    def __init__(
        self,
        *,
        config_dir: Path,
        db: Database,
        secrets: SecretStore,
        enabled: bool,
        client_factory: Callable[[], httpx2.AsyncClient],
        check_interval: float = 6 * 3600,
        initial_delay: float = 120,
        max_defer: float = 24 * 3600,
        tick: float = 10,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.dir = config_dir / "update"
        self._db = db
        self._secrets = secrets
        self.enabled = enabled
        self._client_factory = client_factory
        self._check_interval = check_interval
        self._initial_delay = initial_delay
        self._max_defer = max_defer
        self._tick = tick
        self._clock = clock
        self.phase = Phase.IDLE if enabled else Phase.DISABLED
        self.available: str | None = None
        self.message: str | None = None
        self.last_check: str | None = None
        self._available_since: float | None = None
        self._next_check = 0.0
        self._task: asyncio.Task[None] | None = None
        self.active_downloads: Callable[[], int] = lambda: 0

    # --- nastavení --------------------------------------------------------------

    @property
    def auto(self) -> bool:
        return self._db.get_setting(SETTING_AUTO) != "0"

    def set_auto(self, value: bool) -> None:
        self._db.set_setting(SETTING_AUTO, "1" if value else "0")

    def set_registry(self, user: str | None, token: str | None) -> None:
        if user == "" and not token:
            # prázdné jméno = přihlášení k registru nepoužívat (veřejný obraz)
            self._secrets.delete(REGISTRY_USER, REGISTRY_TOKEN)
            return
        if user is not None:
            if not USER_RE.match(user):
                raise UpdateError("Neplatné uživatelské jméno GitHubu")
            self._secrets.set(REGISTRY_USER, user)
        if token:
            if not TOKEN_RE.match(token):
                raise UpdateError("Token nevypadá jako GitHub token (jen písmena, číslice a _)")
            self._secrets.set(REGISTRY_TOKEN, token)

    def registry(self) -> tuple[str, str] | None:
        user, token = self._secrets.get(REGISTRY_USER), self._secrets.get(REGISTRY_TOKEN)
        return (user, token) if user and token else None

    # --- spolupráce s updaterem ---------------------------------------------------

    def install_script(self) -> None:
        """Zapíše aktuální skript updateru – updater ho při dalším cyklu použije."""
        self.dir.mkdir(parents=True, exist_ok=True)
        target = self.dir / "updater.sh"
        content = UPDATER_SCRIPT.read_bytes().replace(b"\r\n", b"\n")
        if not target.exists() or target.read_bytes() != content:
            target.write_bytes(content)

    def updater_info(self) -> dict[str, Any]:
        info = read_env_file(self.dir / "info.env")
        alive = False
        if info.get("TIME"):
            with contextlib.suppress(ValueError):
                seen = datetime.fromisoformat(info["TIME"].replace("Z", "+00:00"))
                alive = (datetime.now(UTC) - seen).total_seconds() < UPDATER_ALIVE_SECONDS
        return {"running": alive, "image": info.get("IMAGE_REF") or None}

    def repository(self) -> str | None:
        image = self.updater_info()["image"]
        m = IMAGE_RE.match(image or "")
        return m.group(1) if m else None

    def refresh_from_updater(self) -> None:
        """Převezme průběh instalace ze status.env."""
        if not self.enabled:
            return
        st = read_env_file(self.dir / "status.env")
        phase, version = st.get("PHASE"), st.get("VERSION")
        if not phase:
            return
        if phase == "pulling":
            self.phase, self.available = Phase.DOWNLOADING, version
        elif phase == "installing":
            self.phase, self.available = Phase.INSTALLING, version
        elif phase == "error":
            self.phase, self.message = Phase.ERROR, st.get("MESSAGE") or "Aktualizace selhala"
        elif phase == "done":
            if version == __version__:
                self.phase, self.available, self.message = Phase.DONE, None, None
            else:
                self.phase = Phase.ERROR
                self.message = (
                    f"Updater hlásí hotovo, ale běží verze {__version__} místo {version}"
                    " – v compose musí být obraz :latest"
                )

    def acknowledge(self) -> None:
        with contextlib.suppress(OSError):
            (self.dir / "status.env").unlink()
        if self.phase in (Phase.DONE, Phase.ERROR):
            self.phase, self.message = Phase.IDLE, None

    # --- kontrola a instalace -----------------------------------------------------

    async def _remote_versions(self, repo: str, creds: tuple[str, str] | None) -> list[str]:
        """Tagy obrazu. Bez přihlášení (veřejný obraz) nebo s GitHub tokenem (soukromý)."""
        async with self._client_factory() as client:
            params = {"scope": f"repository:{repo}:pull", "service": "ghcr.io"}
            if creds:
                r = await client.get("https://ghcr.io/token", params=params, auth=creds)
            else:
                r = await client.get("https://ghcr.io/token", params=params)
            if r.status_code in (401, 403):
                raise UpdateError(
                    "GitHub token byl odmítnut – zkontroluj ho v Nastavení"
                    if creds
                    else "Obraz je soukromý – zadej GitHub uživatele a token v Nastavení"
                )
            r.raise_for_status()
            token = r.json().get("token")
            r = await client.get(
                f"https://ghcr.io/v2/{repo}/tags/list",
                params={"n": "1000"},
                headers={"Authorization": f"Bearer {token}"},
            )
            if r.status_code in (401, 403, 404):
                raise UpdateError(
                    "Obraz v registru není dostupný – zkontroluj token a jeho práva"
                    if creds
                    else "Obraz není veřejný – zadej GitHub uživatele a token v Nastavení"
                )
            r.raise_for_status()
            return [str(t) for t in (r.json().get("tags") or [])]

    async def check(self) -> None:
        if not self.enabled:
            raise UpdateError("Ve vývojovém režimu jsou aktualizace vypnuté")
        if self.phase in (Phase.DOWNLOADING, Phase.INSTALLING):
            return
        creds = self.registry()  # None = veřejný obraz, stačí anonymní dotaz
        repo = self.repository()
        if not repo:
            raise UpdateError("Pomocný kontejner updater neběží – doplň ho podle návodu")
        self.phase, self.message = Phase.CHECKING, None
        try:
            latest = newest(await self._remote_versions(repo, creds))
        except UpdateError as exc:
            self.phase, self.message = Phase.ERROR, exc.message
            raise
        except (httpx2.HTTPError, ValueError) as exc:
            self.phase = Phase.ERROR
            self.message = f"Registr ghcr.io se nepodařilo kontaktovat ({type(exc).__name__})"
            raise UpdateError(self.message) from exc
        finally:
            self.last_check = _now()
        current = parse_version(__version__)
        if latest and current and (parse_version(latest) or (0, 0, 0)) > current:
            if self.available != latest:
                self._available_since = self._clock()
            self.phase, self.available = Phase.AVAILABLE, latest
            log.info("Je dostupná nová verze %s (běží %s)", latest, __version__)
        else:
            self.phase, self.available = Phase.UP_TO_DATE, None

    def install(self) -> None:
        if not self.enabled:
            raise UpdateError("Ve vývojovém režimu jsou aktualizace vypnuté")
        if self.phase != Phase.AVAILABLE or not self.available:
            raise UpdateError("Není co instalovat – nejdřív zkontroluj aktualizace")
        if not self.updater_info()["running"]:
            raise UpdateError("Pomocný kontejner updater neběží – doplň ho podle návodu")
        creds = self.registry() or ("", "")  # bez tokenu updater stahuje veřejný obraz
        if creds[1] and (not USER_RE.match(creds[0]) or not TOKEN_RE.match(creds[1])):
            raise UpdateError("Neplatný GitHub uživatel nebo token")
        if not SEMVER.match(self.available):
            raise UpdateError("Neplatná verze")
        self.dir.mkdir(parents=True, exist_ok=True)
        with contextlib.suppress(OSError):
            (self.dir / "status.env").unlink()
        tmp = self.dir / "request.env.tmp"
        tmp.write_text(
            f"VERSION='{self.available}'\nCONTAINER='nas-downloader'\n"
            f"REGISTRY_USER='{creds[0]}'\nREGISTRY_TOKEN='{creds[1]}'\n",
            encoding="utf-8",
            newline="\n",
        )
        with contextlib.suppress(OSError):
            tmp.chmod(0o600)
        tmp.replace(self.dir / "request.env")
        self.phase, self.message = Phase.DOWNLOADING, None
        log.info("Žádost o instalaci verze %s předána updateru", self.available)

    # --- smyčka -------------------------------------------------------------------

    async def tick_once(self) -> None:
        """Jeden krok automatu (odděleně kvůli testům)."""
        self.refresh_from_updater()
        if not self.enabled or not self.auto:
            return
        now = self._clock()
        if now >= self._next_check and self.phase not in (Phase.DOWNLOADING, Phase.INSTALLING):
            self._next_check = now + self._check_interval
            with contextlib.suppress(UpdateError):
                await self.check()
        if self.phase == Phase.AVAILABLE:
            waited = now - (self._available_since or now)
            if self.active_downloads() == 0 or waited >= self._max_defer:
                with contextlib.suppress(UpdateError):
                    self.install()

    async def _loop(self) -> None:
        self._next_check = self._clock() + self._initial_delay
        while True:
            try:
                await self.tick_once()
            except Exception:
                log.exception("Chyba v plánovači aktualizací")
            await asyncio.sleep(self._tick)

    def start(self, db_active: Callable[[], int] | None = None) -> None:
        if db_active:
            self.active_downloads = db_active
        if self.enabled:
            with contextlib.suppress(OSError):
                self.install_script()
            self.refresh_from_updater()
        self._task = asyncio.create_task(self._loop(), name="updates")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task

    def snapshot(self) -> dict[str, Any]:
        self.refresh_from_updater()
        return {
            "enabled": self.enabled,
            "phase": self.phase.value,
            "current": __version__,
            "available": self.available,
            "message": self.message,
            "last_check": self.last_check,
            "auto": self.auto,
            "registry_user": self._secrets.get(REGISTRY_USER),
            "has_token": bool(self._secrets.get(REGISTRY_TOKEN)),
            "updater": self.updater_info(),
        }


def count_active(db: Database) -> int:
    return sum(1 for d in db.all() if d.status in ACTIVE_STATUSES)
