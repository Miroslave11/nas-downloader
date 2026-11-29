"""Cíle uložení, obecné nastavení a „Stáhnout do tohoto PC“."""

from __future__ import annotations

import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from downloader.app import create_app
from downloader.config import Settings
from downloader.db import Database
from downloader.targets import MARKER, TargetError, TargetStore, check_target, normalize_path
from tests.fake_server import PAYLOAD, FakeServer
from tests.helpers import setup_auth


@pytest.fixture
def data(tmp_path: Path) -> Path:
    d = tmp_path / "data"
    d.mkdir()
    return d


@pytest.fixture
def store(tmp_path: Path, data: Path) -> Iterator[TargetStore]:
    db = Database(tmp_path / "config" / "downloader.db")
    yield TargetStore(db, data)
    db.close()


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("stazene", "stazene"),
        ("/data/stazene", "stazene"),
        ("/data", ""),
        ("filmy\\serialy/", "filmy/serialy"),
        ("./filmy", "filmy"),
        ("", ""),
    ],
)
def test_normalize_path(data: Path, raw: str, expected: str) -> None:
    assert normalize_path(data, raw) == expected


@pytest.mark.parametrize("raw", ["../etc", "stazene/../../x", "/data/../config"])
def test_normalize_path_rejects_escape(data: Path, raw: str) -> None:
    with pytest.raises(TargetError):
        normalize_path(data, raw)


def test_check_target_requires_marker(data: Path) -> None:
    folder = data / "pc-kancelar"
    assert check_target(folder) is not None  # neexistuje
    folder.mkdir()
    problem = check_target(folder)
    assert problem is not None and "připojená" in problem  # prázdný přípojný bod
    (folder / MARKER).write_text("x")
    assert check_target(folder) is None


def test_seed_creates_targets_for_subfolders(store: TargetStore, data: Path) -> None:
    (data / "stazene").mkdir()
    (data / "filmy").mkdir()
    (data / ".skryta").mkdir()
    assert store.seed() == 2
    infos = store.all()
    assert [t.name for t in infos] == ["Filmy", "Stazene"]
    assert [t.name for t in infos if t.is_default] == ["Stazene"]  # „stažené“ má přednost
    assert all(t.available for t in infos)
    assert (data / "filmy" / MARKER).is_file()
    assert store.seed() == 0  # podruhé nic


def test_seed_without_subfolders_uses_data_root(store: TargetStore, data: Path) -> None:
    assert store.seed() == 1
    t = store.default()
    assert t is not None and t.path == "" and t.name == "Stažené"


def test_create_update_delete_and_default(store: TargetStore, data: Path) -> None:
    (data / "a").mkdir()
    (data / "b").mkdir()
    a = store.create("NAS – A", "a")
    assert a.is_default  # první cíl je výchozí
    b = store.create("NAS – B", "/data/b", is_default=True)
    assert store.default() == store.get(b.id)
    with pytest.raises(TargetError, match="už existuje"):
        store.create("NAS – B", "a")
    with pytest.raises(TargetError, match="neexistuje"):
        store.create("Chybí", "neni-tu")
    store.update(a.id, "NAS – A2", "a", is_default=False)
    assert store.get(a.id).name == "NAS – A2"
    store.delete(b.id)
    d = store.default()
    assert d is not None and d.id == a.id  # výchozí přešel na zbývající


def make_settings(tmp_path: Path) -> Settings:
    return Settings(
        env="dev",
        host="127.0.0.1",
        port=8080,
        config_dir=tmp_path / "config",
        data_dir=tmp_path / "data",
    )


def wait_status(client: TestClient, item_id: int, status: str) -> dict[str, object]:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        for item in client.get("/api/downloads").json()["items"]:
            if item["id"] == item_id and item["status"] == status:
                return item  # type: ignore[no-any-return]
        time.sleep(0.02)
    raise AssertionError(f"#{item_id} nedosáhl stavu {status}")


def test_api_targets_settings_and_file(tmp_path: Path, data: Path) -> None:
    (data / "stazene").mkdir()
    (data / "filmy").mkdir()
    server = FakeServer()
    app = create_app(
        make_settings(tmp_path), client_factory=server.client, tick=0.02, retry_delays=(0,)
    )
    with TestClient(app) as client:
        setup_auth(client)
        targets = client.get("/api/targets").json()["targets"]
        assert {t["name"] for t in targets} == {"Filmy", "Stazene"}
        filmy = next(t for t in targets if t["name"] == "Filmy")
        assert filmy["display_path"] == "/data/filmy" and filmy["available"]

        assert set(client.get("/api/folders").json()["folders"]) == {"filmy", "stazene"}

        r = client.post("/api/targets", json={"name": "Spatne", "path": "../x"})
        assert r.status_code == 422

        stazene = next(t for t in targets if t["name"] == "Stazene")
        r = client.put(
            f"/api/targets/{stazene['id']}",
            json={"name": "NAS – Stažené", "path": "stazene", "is_default": True},
        )
        assert r.status_code == 200

        # stažení do zvoleného cíle
        r = client.post(
            "/api/downloads",
            json={"urls": ["https://example.com/ukazka.zip"], "target_id": filmy["id"]},
        )
        item = r.json()["added"][0]
        assert item["target_name"] == "Filmy"
        wait_status(client, item["id"], "completed")
        assert (data / "filmy" / "ukazka.zip").read_bytes() == PAYLOAD

        # „Stáhnout do tohoto PC“
        r = client.get(f"/api/downloads/{item['id']}/file")
        assert r.status_code == 200
        assert r.content == PAYLOAD
        assert "ukazka.zip" in r.headers["content-disposition"]
        (data / "filmy" / "ukazka.zip").unlink()
        assert client.get(f"/api/downloads/{item['id']}/file").status_code == 404

        # odpojená složka PC → stahování se nepovede, nic se neuloží na NAS
        (data / "filmy" / MARKER).unlink()
        r = client.post(
            "/api/downloads",
            json={"urls": ["https://example.com/druhy.zip"], "target_id": filmy["id"]},
        )
        failed = wait_status(client, r.json()["added"][0]["id"], "failed")
        assert "připojená" in str(failed["error"])
        assert not (data / "filmy" / "druhy.zip").exists()

        # obecné nastavení
        assert client.get("/api/settings").json() == {"max_concurrent": 3}
        assert client.put("/api/settings", json={"max_concurrent": 5}).status_code == 200
        assert client.get("/api/downloads").json()["max_concurrent"] == 5
        assert client.put("/api/settings", json={"max_concurrent": 0}).status_code == 422

        assert client.delete(f"/api/targets/{filmy['id']}").status_code == 200
        assert client.delete(f"/api/targets/{filmy['id']}").status_code == 404
