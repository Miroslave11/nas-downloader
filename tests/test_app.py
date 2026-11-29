import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from downloader import __version__
from downloader.app import create_app, is_writable
from downloader.config import Settings
from tests.helpers import setup_auth


def make_settings(tmp_path: Path, env: str = "dev") -> Settings:
    return Settings(
        env="dev" if env == "dev" else "prod",
        host="127.0.0.1",
        port=8080,
        config_dir=tmp_path / "config",
        data_dir=tmp_path / "data",
    )


def test_health_ok_and_creates_dirs(tmp_path: Path) -> None:
    with TestClient(create_app(make_settings(tmp_path))) as client:
        setup_auth(client)
        r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body == {
        "status": "ok",
        "version": __version__,
        "env": "dev",
        "checks": {"config_writable": True, "data_writable": True},
        "default_target": "Stažené",
    }
    assert (tmp_path / "config").is_dir()
    assert (tmp_path / "data").is_dir()


@pytest.mark.skipif(
    sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0),
    reason="oprávnění složek nelze takto simulovat na Windows ani pod rootem",
)
def test_health_degraded_when_data_not_writable(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    settings.data_dir.mkdir()
    settings.data_dir.chmod(0o500)
    try:
        with TestClient(create_app(settings)) as client:
            setup_auth(client)
            body = client.get("/api/health").json()
    finally:
        settings.data_dir.chmod(0o700)
    assert body["status"] == "degraded"
    assert body["checks"]["data_writable"] is False


def test_health_ignores_root_owned_data_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Synology: /data patří rootovi, připojená je jen podsložka – to není chyba."""
    settings = make_settings(tmp_path)
    (settings.data_dir / "stazene").mkdir(parents=True)
    real = is_writable

    def fake(directory: Path, *, create: bool = True) -> bool:
        if directory == settings.data_dir:
            return False  # jako root:root na NAS
        return real(directory, create=create)

    monkeypatch.setattr("downloader.app.is_writable", fake)
    with TestClient(create_app(settings)) as client:
        setup_auth(client)
        body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["checks"]["data_writable"] is True
    assert body["default_target"] == "Stazene"


def test_is_writable_false_for_file_path(tmp_path: Path) -> None:
    f = tmp_path / "soubor.txt"
    f.write_text("x")
    assert is_writable(f) is False


def test_index_page_is_served(tmp_path: Path) -> None:
    with TestClient(create_app(make_settings(tmp_path))) as client:
        setup_auth(client)
        r = client.get("/")
        assert r.status_code == 200
        assert "Downloader" in r.text
        assert client.get("/fronta.js").status_code == 200
        assert client.get("/common.js").status_code == 200
        assert client.get("/VERSION").text.strip() == __version__
        assert client.get("/nastaveni.html").status_code == 200
        assert client.get("/app.css").status_code == 200


def test_api_docs_only_in_dev(tmp_path: Path) -> None:
    with TestClient(create_app(make_settings(tmp_path, "dev"))) as client:
        assert client.get("/api/docs").status_code == 200
    with TestClient(create_app(make_settings(tmp_path, "prod"))) as client:
        assert client.get("/api/docs").status_code == 404


def test_api_add_and_download(tmp_path: Path) -> None:
    import time

    from tests.fake_server import PAYLOAD, FakeServer

    server = FakeServer()
    settings = make_settings(tmp_path)
    (settings.data_dir / "stazene").mkdir(parents=True)
    app = create_app(settings, client_factory=server.client, tick=0.02)
    with TestClient(app) as client:
        setup_auth(client)
        r = client.post(
            "/api/downloads",
            json={"urls": ["https://example.com/ukazka.zip", "ftp://spatne"], "user": "Jana"},
        )
        assert r.status_code == 200
        body = r.json()
        assert len(body["added"]) == 1
        assert body["rejected"][0]["url"] == "ftp://spatne"

        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            items = client.get("/api/downloads").json()["items"]
            if items[0]["status"] == "completed":
                break
            time.sleep(0.02)
        item = items[0]
        assert item["status"] == "completed"
        assert item["progress"] == 100.0
        assert item["user"] == "Jana"
        assert item["host_label"] == "Přímý odkaz"
    assert (settings.data_dir / "stazene" / "ukazka.zip").read_bytes() == PAYLOAD


def test_api_rejects_empty_list(tmp_path: Path) -> None:
    with TestClient(create_app(make_settings(tmp_path))) as client:
        setup_auth(client)
        assert client.post("/api/downloads", json={"urls": []}).status_code == 422
