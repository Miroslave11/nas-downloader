"""Automatické aktualizace: stavový automat, registr, předání updateru a skript updateru."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import httpx2
import pytest
from fastapi.testclient import TestClient

from downloader import __version__
from downloader.app import create_app
from downloader.config import Settings
from downloader.db import Database
from downloader.secrets_store import SecretStore
from downloader.update import (
    UPDATER_SCRIPT,
    Phase,
    UpdateError,
    UpdateService,
    newest,
    parse_version,
    read_env_file,
)
from tests.helpers import setup_auth

USER = "uzivatel-gh"
TOKEN = "ghp_" + "x" * 36  # vymyšlený token ve správném tvaru  # privacy-scan: ignore
IMAGE = "ghcr.io/vlastnik/nas-downloader:latest"


def bump(v: str, part: int = 1) -> str:
    nums = [int(x) for x in v.split(".")]
    nums[part] += 1
    if part < 2:
        nums[2] = 0
    return ".".join(map(str, nums))


class FakeRegistry:
    def __init__(self, tags: list[str], *, accept: bool = True, public: bool = False) -> None:
        self.tags = tags
        self.accept = accept
        self.public = public  # veřejný obraz: anonymní token bez přihlášení

    def handler(self, request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/token":
            if not self.accept:
                return httpx2.Response(401)
            if "authorization" not in request.headers:
                if not self.public:
                    return httpx2.Response(401)
                return httpx2.Response(200, json={"token": "reg-token"})
            assert request.headers["authorization"].startswith("Basic ")
            return httpx2.Response(200, json={"token": "reg-token"})
        if request.url.path == "/v2/vlastnik/nas-downloader/tags/list":
            assert request.headers["authorization"] == "Bearer reg-token"
            return httpx2.Response(200, json={"tags": self.tags})
        return httpx2.Response(404)

    def client(self) -> httpx2.AsyncClient:
        return httpx2.AsyncClient(transport=httpx2.MockTransport(self.handler))


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    database = Database(tmp_path / "downloader.db")
    yield database
    database.close()


def make_service(
    tmp_path: Path, db: Database, registry: FakeRegistry, *, login: bool = True, **kw: object
) -> UpdateService:
    secrets = SecretStore(tmp_path / "secrets.json")
    svc = UpdateService(
        config_dir=tmp_path,
        db=db,
        secrets=secrets,
        enabled=True,
        client_factory=registry.client,
        **kw,  # type: ignore[arg-type]
    )
    if login:
        svc.set_registry(USER, TOKEN)
    return svc


def updater_alive(svc: UpdateService, image: str = IMAGE) -> None:
    svc.dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    (svc.dir / "info.env").write_text(f"UPDATER=1\nIMAGE_REF={image}\nTIME={now}\n")


def phase_of(svc: UpdateService) -> Phase:
    return svc.phase  # funkce zabrání zúžení typu v mypy mezi kroky automatu


def test_versions() -> None:
    assert parse_version("v1.2.3") == (1, 2, 3)
    assert parse_version("latest") is None
    assert newest(["latest", "dev", "0.9.0", "0.10.0", "0.10", "sha-abc"]) == "0.10.0"
    assert newest(["dev"]) is None


async def test_check_finds_newer_version(tmp_path: Path, db: Database) -> None:
    newer = bump(__version__)
    svc = make_service(tmp_path, db, FakeRegistry(["latest", __version__, newer]))
    with pytest.raises(UpdateError, match="updater neběží"):
        await svc.check()
    updater_alive(svc)
    assert svc.repository() == "vlastnik/nas-downloader"
    await svc.check()
    assert phase_of(svc) == Phase.AVAILABLE and svc.available == newer
    assert svc.last_check is not None


async def test_check_up_to_date_and_bad_token(tmp_path: Path, db: Database) -> None:
    svc = make_service(tmp_path, db, FakeRegistry([__version__, "0.0.1"]))
    updater_alive(svc)
    await svc.check()
    assert phase_of(svc) == Phase.UP_TO_DATE
    svc2 = make_service(tmp_path, db, FakeRegistry([], accept=False))
    updater_alive(svc2)
    with pytest.raises(UpdateError, match="token"):
        await svc2.check()
    assert phase_of(svc2) == Phase.ERROR


async def test_public_image_without_token(tmp_path: Path, db: Database) -> None:
    newer = bump(__version__)
    svc = make_service(tmp_path, db, FakeRegistry([__version__, newer], public=True), login=False)
    updater_alive(svc)
    await svc.check()
    assert phase_of(svc) == Phase.AVAILABLE and svc.available == newer
    svc.install()
    request = (svc.dir / "request.env").read_text(encoding="utf-8")
    assert f"VERSION='{newer}'" in request and "REGISTRY_TOKEN=''" in request


async def test_private_image_without_token_explains(tmp_path: Path, db: Database) -> None:
    svc = make_service(tmp_path, db, FakeRegistry([]), login=False)
    updater_alive(svc)
    with pytest.raises(UpdateError, match="soukromý"):
        await svc.check()


def test_empty_user_clears_login(tmp_path: Path, db: Database) -> None:
    svc = make_service(tmp_path, db, FakeRegistry([]))
    assert svc.registry() == (USER, TOKEN)
    svc.set_registry("", None)
    assert svc.registry() is None


def test_registry_validation(tmp_path: Path, db: Database) -> None:
    svc = make_service(tmp_path, db, FakeRegistry([]))
    with pytest.raises(UpdateError):
        svc.set_registry("spatne jmeno", None)
    with pytest.raises(UpdateError):
        svc.set_registry(None, "kratky'; rm -rf /")


async def test_install_writes_request_and_follows_status(tmp_path: Path, db: Database) -> None:
    newer = bump(__version__, 2)
    svc = make_service(tmp_path, db, FakeRegistry([newer]))
    updater_alive(svc)
    with pytest.raises(UpdateError, match="Není co"):
        svc.install()
    await svc.check()
    svc.install()
    req = read_env_file(svc.dir / "request.env")
    assert req == {
        "VERSION": newer,
        "CONTAINER": "nas-downloader",
        "REGISTRY_USER": USER,
        "REGISTRY_TOKEN": TOKEN,
    }
    assert phase_of(svc) == Phase.DOWNLOADING

    (svc.dir / "status.env").write_text(f"PHASE=installing\nVERSION={newer}\n")
    svc.refresh_from_updater()
    assert phase_of(svc) == Phase.INSTALLING

    # po restartu běží stále stará verze → chyba s vysvětlením
    (svc.dir / "status.env").write_text(f"PHASE=done\nVERSION={newer}\n")
    svc.refresh_from_updater()
    assert phase_of(svc) == Phase.ERROR and ":latest" in (svc.message or "")

    # nová verze běží → hotovo, hlášku jde potvrdit
    (svc.dir / "status.env").write_text(f"PHASE=done\nVERSION={__version__}\n")
    svc.refresh_from_updater()
    assert phase_of(svc) == Phase.DONE
    svc.acknowledge()
    assert phase_of(svc) == Phase.IDLE and not (svc.dir / "status.env").exists()


async def test_auto_install_waits_for_downloads(tmp_path: Path, db: Database) -> None:
    clock = [1000.0]
    newer = bump(__version__)
    svc = make_service(tmp_path, db, FakeRegistry([newer]), clock=lambda: clock[0], max_defer=3600)
    updater_alive(svc)
    active = [2]
    svc.active_downloads = lambda: active[0]

    await svc.tick_once()  # zkontroluje, ale stahuje se → čeká
    assert phase_of(svc) == Phase.AVAILABLE
    assert not (svc.dir / "request.env").exists()

    active[0] = 0
    await svc.tick_once()  # nic se nestahuje → instaluje
    assert phase_of(svc) == Phase.DOWNLOADING
    assert (svc.dir / "request.env").exists()


async def test_auto_install_after_max_defer(tmp_path: Path, db: Database) -> None:
    clock = [1000.0]
    svc = make_service(
        tmp_path, db, FakeRegistry([bump(__version__)]), clock=lambda: clock[0], max_defer=60
    )
    updater_alive(svc)
    svc.active_downloads = lambda: 5
    await svc.tick_once()
    assert phase_of(svc) == Phase.AVAILABLE
    clock[0] += 61
    await svc.tick_once()
    assert phase_of(svc) == Phase.DOWNLOADING


async def test_auto_switch_off_and_dev_disabled(tmp_path: Path, db: Database) -> None:
    svc = make_service(tmp_path, db, FakeRegistry([bump(__version__)]))
    updater_alive(svc)
    svc.set_auto(False)
    await svc.tick_once()
    assert phase_of(svc) == Phase.IDLE
    dev = UpdateService(
        config_dir=tmp_path / "dev",
        db=db,
        secrets=SecretStore(tmp_path / "s2.json"),
        enabled=False,
        client_factory=FakeRegistry([]).client,
    )
    assert dev.phase == Phase.DISABLED
    with pytest.raises(UpdateError, match="vývojovém"):
        await dev.check()


def test_api(tmp_path: Path) -> None:
    newer = bump(__version__)
    reg = FakeRegistry([newer])
    (tmp_path / "data").mkdir()
    settings = Settings(
        env="prod",
        host="127.0.0.1",
        port=8080,
        config_dir=tmp_path / "config",
        data_dir=tmp_path / "data",
    )
    with TestClient(create_app(settings, client_factory=reg.client)) as client:
        setup_auth(client)
        st = client.get("/api/update").json()
        assert st["enabled"] and st["auto"] and st["phase"] == "idle"
        assert st["current"] == __version__
        # updater zapíše svůj skript do config/update
        assert (tmp_path / "config/update/updater.sh").read_bytes() == UPDATER_SCRIPT.read_bytes()

        assert client.post("/api/update/check").status_code == 409  # soukromý obraz bez tokenu
        r = client.put(
            "/api/update/settings",
            json={"registry_user": USER, "registry_token": TOKEN, "auto": False},
        )
        assert r.status_code == 200 and r.json()["has_token"] and not r.json()["auto"]
        assert TOKEN not in r.text
        assert client.put("/api/update/settings", json={"registry_token": "x"}).status_code == 422

        updater_alive(client.app.state.updates)  # type: ignore[attr-defined]
        r = client.post("/api/update/check")
        assert r.json()["phase"] == "available" and r.json()["available"] == newer
        assert client.post("/api/update/install").json()["phase"] == "downloading"
        assert client.get("/api/changelog").text.startswith("# Changelog")


@pytest.mark.skipif(shutil.which("sh") is None, reason="chybí sh")
def test_updater_script_with_fake_docker(tmp_path: Path) -> None:
    """Skript updateru proti napodobenině příkazu docker (zaznamenává volání)."""
    project = tmp_path / "project"
    upd = project / "config" / "update"
    upd.mkdir(parents=True)
    (project / "compose.yaml").write_text("services: {}\n")
    (upd / "request.env").write_text(
        f"VERSION='9.9.9'\nCONTAINER='nas-downloader'\nREGISTRY_USER='{USER}'\nREGISTRY_TOKEN='{TOKEN}'\n"
    )
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "docker.log"
    fake = bin_dir / "docker"
    fake.write_text(
        "#!/bin/sh\n"
        f'echo "$*" >> "{log.as_posix()}"\n'
        'case "$*" in\n'
        '  *"Config.Image"*) echo "ghcr.io/vlastnik/nas-downloader:latest" ;;\n'
        '  *"compose.project.working_dir"*) echo "/volume1/docker/nas-downloader" ;;\n'
        '  *"compose.project"*) echo "nas-downloader" ;;\n'
        '  *"compose.service"*) echo "downloader" ;;\n'
        "  login*) cat > /dev/null ;;\n"
        "esac\n"
        "exit 0\n",
        newline="\n",
    )
    fake.chmod(0o755)
    env = {
        "PATH": f"{bin_dir.as_posix()}:/usr/bin:/bin",
        "PROJECT_DIR": project.as_posix(),
        "UPDATER_ONCE": "1",
    }
    script = UPDATER_SCRIPT.as_posix()
    subprocess.run(["sh", script], env=env, check=True, capture_output=True, timeout=30)  # noqa: S603, S607

    status = read_env_file(upd / "status.env")
    assert status["PHASE"] == "done" and status["VERSION"] == "9.9.9"
    assert not (upd / "request.env").exists()
    assert read_env_file(upd / "info.env")["IMAGE_REF"] == IMAGE
    calls = log.read_text()
    assert "login ghcr.io -u uzivatel-gh --password-stdin" in calls
    assert "pull ghcr.io/vlastnik/nas-downloader:latest" in calls
    assert (
        "compose -p nas-downloader --project-directory /volume1/docker/nas-downloader"
        f" -f {project.as_posix()}/compose.yaml up -d --no-deps downloader" in calls
    )
    assert TOKEN not in calls  # token jde přes stdin, ne v argumentech
