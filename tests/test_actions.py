"""Akce uživatele: pauza, pokračování, zrušení, nový pokus, odebrání."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from downloader.app import create_app, event_stream
from downloader.config import Settings
from downloader.db import Database
from downloader.files import part_path
from downloader.manager import ActionError, DownloadManager, NotFoundError
from downloader.models import Status
from tests.fake_server import PAYLOAD, FakeServer
from tests.helpers import find_item, setup_auth
from tests.test_manager import make_manager, run_to_end, status_of, wait_for

URL = "https://example.com/soubory/ukazka.zip"


@pytest.fixture
def target(tmp_path: Path) -> Path:
    d = tmp_path / "data" / "stazene"
    d.mkdir(parents=True)
    return d


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    database = Database(tmp_path / "config" / "downloader.db")
    yield database
    database.close()


async def started_slow(db: Database, target: Path) -> tuple[DownloadManager, FakeServer, int]:
    server = FakeServer(chunk_delay=0.02)
    mgr = make_manager(db, server, persist_interval=0.0)
    item = mgr.add([URL], None, target).added[0]
    await mgr.start()
    await wait_for(lambda: server.sent >= 150_000)
    return mgr, server, item.id


async def test_pause_and_resume_continues_from_part(db: Database, target: Path) -> None:
    mgr, server, item_id = await started_slow(db, target)
    try:
        await mgr.pause(item_id)
        d = db.get(item_id)
        assert d is not None and d.status == Status.PAUSED
        assert d.size_done >= 150_000
        part_size = part_path(target, item_id).stat().st_size
        await asyncio.sleep(0.1)
        assert status_of(db, d) == Status.PAUSED  # plánovač ho nespustí

        server.chunk_delay = 0.0
        await mgr.resume(item_id)
        await wait_for(lambda: status_of(db, d) == Status.COMPLETED)
        assert server.requests[-1].headers["range"] == f"bytes={part_size}-"
        assert (target / "ukazka.zip").read_bytes() == PAYLOAD
    finally:
        await mgr.stop()


async def test_cancel_running_deletes_part(db: Database, target: Path) -> None:
    mgr, _server, item_id = await started_slow(db, target)
    try:
        await mgr.cancel(item_id)
        d = db.get(item_id)
        assert d is not None and d.status == Status.CANCELED and d.size_done == 0
        assert not part_path(target, item_id).exists()
    finally:
        await mgr.stop()


async def test_retry_after_cancel_downloads_again(db: Database, target: Path) -> None:
    mgr, server, item_id = await started_slow(db, target)
    try:
        await mgr.cancel(item_id)
        server.chunk_delay = 0.0
        await mgr.retry(item_id)
        d = db.get(item_id)
        assert d is not None and d.attempts == 0
        await wait_for(lambda: status_of(db, d) == Status.COMPLETED)
        assert (target / "ukazka.zip").read_bytes() == PAYLOAD
    finally:
        await mgr.stop()


async def test_remove_running_deletes_record_and_part(db: Database, target: Path) -> None:
    mgr, _server, item_id = await started_slow(db, target)
    try:
        await mgr.remove(item_id)
        assert db.get(item_id) is None
        assert not part_path(target, item_id).exists()
        assert item_id not in mgr.active_ids
    finally:
        await mgr.stop()


async def test_remove_completed_keeps_file(db: Database, target: Path) -> None:
    mgr = make_manager(db, FakeServer())
    item = mgr.add([URL], None, target).added[0]
    await run_to_end(db, mgr, item)
    await mgr.remove(item.id)
    assert db.get(item.id) is None
    assert (target / "ukazka.zip").read_bytes() == PAYLOAD


async def test_pause_queued_and_pause_all_resume_all(db: Database, target: Path) -> None:
    gate = asyncio.Event()
    server = FakeServer(gate=gate)
    mgr = make_manager(db, server, max_concurrent=1)
    items = mgr.add([f"https://example.com/{i}.bin" for i in range(3)], None, target).added
    await mgr.start()
    try:
        await wait_for(lambda: len(server.requests) == 1)
        assert await mgr.pause_all() == 3
        assert all(status_of(db, i) == Status.PAUSED for i in items)
        gate.set()
        assert await mgr.resume_all() == 3
        await wait_for(lambda: all(status_of(db, i) == Status.COMPLETED for i in items))
    finally:
        await mgr.stop()


async def test_invalid_actions_raise(db: Database, target: Path) -> None:
    mgr = make_manager(db, FakeServer())
    item = mgr.add([URL], None, target).added[0]
    with pytest.raises(ActionError):
        await mgr.retry(item.id)  # čekající nejde „zkusit znovu“
    with pytest.raises(ActionError):
        await mgr.cancel(item.id + 999)
    db.update(item.id, status=Status.COMPLETED)
    with pytest.raises(ActionError):
        await mgr.cancel(item.id)
    with pytest.raises(ActionError):
        await mgr.pause(item.id)
    with pytest.raises(NotFoundError):
        await mgr.remove(12345)


async def test_event_stream_sends_only_changes() -> None:
    states = iter([{"n": 1}, {"n": 1}, {"n": 2}])

    async def never() -> bool:
        return False

    events = [
        e
        async for e in event_stream(
            lambda: next(states), never, interval=0.0, max_events=2, heartbeat=99
        )
    ]
    assert len(events) == 2
    assert json.loads(events[0].split("data: ", 1)[1]) == {"n": 1}
    assert json.loads(events[1].split("data: ", 1)[1]) == {"n": 2}


def test_api_actions(tmp_path: Path) -> None:
    import time

    server = FakeServer(chunk_delay=0.02)
    settings = Settings(
        env="dev",
        host="127.0.0.1",
        port=8080,
        config_dir=tmp_path / "config",
        data_dir=tmp_path / "data",
    )
    (settings.data_dir / "stazene").mkdir(parents=True)
    app = create_app(settings, client_factory=server.client, tick=0.02, persist_interval=0.0)
    with TestClient(app) as client:
        setup_auth(client)
        item_id = client.post("/api/downloads", json={"urls": [URL]}).json()["added"][0]["id"]
        deadline = time.monotonic() + 5
        while server.sent < 100_000 and time.monotonic() < deadline:
            time.sleep(0.01)

        r = client.post(f"/api/downloads/{item_id}/pause")
        assert r.status_code == 200
        assert r.json()["items"][0]["status"] == "paused"

        assert client.post(f"/api/downloads/{item_id}/retry").status_code == 409
        assert client.post(f"/api/downloads/{item_id}/nesmysl").status_code == 404
        assert client.post("/api/downloads/999/pause").status_code == 404

        r = client.post(f"/api/downloads/{item_id}/cancel")
        assert r.json()["items"] == []  # zrušené hned mizí z Fronty
        assert find_item(client, item_id)["status"] == "canceled"  # type: ignore[index]
        r = client.delete(f"/api/downloads/{item_id}")
        assert r.status_code == 200 and r.json()["items"] == []
