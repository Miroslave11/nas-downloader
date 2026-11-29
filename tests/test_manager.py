"""Testy správce stahování proti testovacímu serveru v paměti."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from downloader.db import Database
from downloader.files import part_path
from downloader.hosts import default_registry
from downloader.manager import DownloadManager
from downloader.models import Download, Status
from tests.fake_server import PAYLOAD, FakeServer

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


def make_manager(db: Database, server: FakeServer, **kw: object) -> DownloadManager:
    opts: dict[str, object] = {
        "client_factory": server.client,
        "retry_delays": (0,),
        "tick": 0.02,
        "chunk_size": 64 * 1024,
    }
    opts.update(kw)
    return DownloadManager(db, default_registry(), **opts)  # type: ignore[arg-type]


async def wait_for(pred: Callable[[], bool], timeout: float = 5.0) -> None:
    async def loop() -> None:
        while not pred():
            await asyncio.sleep(0.01)

    await asyncio.wait_for(loop(), timeout)


def status_of(db: Database, item: Download) -> Status:
    d = db.get(item.id)
    assert d is not None
    return d.status


async def run_to_end(db: Database, mgr: DownloadManager, item: Download) -> Download:
    await mgr.start()
    try:
        await wait_for(lambda: status_of(db, item) in (Status.COMPLETED, Status.FAILED))
    finally:
        await mgr.stop()
    d = db.get(item.id)
    assert d is not None
    return d


async def test_full_download(db: Database, target: Path) -> None:
    server = FakeServer()
    mgr = make_manager(db, server)
    item = mgr.add([URL], "Petr", target).added[0]
    d = await run_to_end(db, mgr, item)
    assert d.status == Status.COMPLETED
    assert d.filename == "ukazka.zip"
    assert d.size_done == d.size_total == len(PAYLOAD)
    assert d.attempts == 1
    assert d.user_name == "Petr"
    assert (target / "ukazka.zip").read_bytes() == PAYLOAD
    assert not list(target.glob(".nasdl-*"))


async def test_resume_uses_range(db: Database, target: Path) -> None:
    server = FakeServer()
    mgr = make_manager(db, server)
    item = mgr.add([URL], None, target).added[0]
    part_path(target, item.id).write_bytes(PAYLOAD[:100_000])
    d = await run_to_end(db, mgr, item)
    assert d.status == Status.COMPLETED
    assert server.requests[0].headers["range"] == "bytes=100000-"
    assert server.sent == len(PAYLOAD) - 100_000  # nestahovalo se od nuly
    assert (target / "ukazka.zip").read_bytes() == PAYLOAD


async def test_server_without_range_restarts_from_zero(db: Database, target: Path) -> None:
    server = FakeServer(supports_range=False)
    mgr = make_manager(db, server)
    item = mgr.add([URL], None, target).added[0]
    part_path(target, item.id).write_bytes(b"x" * 5000)  # neplatný začátek
    d = await run_to_end(db, mgr, item)
    assert d.status == Status.COMPLETED
    assert (target / "ukazka.zip").read_bytes() == PAYLOAD


async def test_already_complete_part_finishes_on_416(db: Database, target: Path) -> None:
    server = FakeServer()
    mgr = make_manager(db, server)
    item = mgr.add([URL], None, target).added[0]
    db.update(item.id, filename="ukazka.zip", size_total=len(PAYLOAD))
    part_path(target, item.id).write_bytes(PAYLOAD)
    d = await run_to_end(db, mgr, item)
    assert d.status == Status.COMPLETED
    assert (target / "ukazka.zip").read_bytes() == PAYLOAD


async def test_connection_drop_is_retried_and_resumed(db: Database, target: Path) -> None:
    server = FakeServer(fail_times=1, fail_after=300_000)
    mgr = make_manager(db, server)
    item = mgr.add([URL], None, target).added[0]
    d = await run_to_end(db, mgr, item)
    assert d.status == Status.COMPLETED
    assert d.attempts == 2
    assert "range" in server.requests[1].headers
    assert (target / "ukazka.zip").read_bytes() == PAYLOAD


async def test_404_fails_without_retry(db: Database, target: Path) -> None:
    server = FakeServer(status=404)
    mgr = make_manager(db, server)
    item = mgr.add([URL], None, target).added[0]
    d = await run_to_end(db, mgr, item)
    assert d.status == Status.FAILED
    assert d.attempts == 1
    assert d.error is not None and "nebyl nalezen" in d.error


async def test_server_error_exhausts_attempts(db: Database, target: Path) -> None:
    server = FakeServer(status=503)
    mgr = make_manager(db, server, max_attempts=3)
    item = mgr.add([URL], None, target).added[0]
    d = await run_to_end(db, mgr, item)
    assert d.status == Status.FAILED
    assert d.attempts == 3
    assert d.error is not None and "po 3 pokusech" in d.error
    assert len(server.requests) == 3


async def test_name_collision_gets_suffix(db: Database, target: Path) -> None:
    (target / "ukazka.zip").write_bytes(b"puvodni")
    server = FakeServer()
    mgr = make_manager(db, server)
    item = mgr.add([URL], None, target).added[0]
    d = await run_to_end(db, mgr, item)
    assert d.filename == "ukazka (2).zip"
    assert (target / "ukazka.zip").read_bytes() == b"puvodni"
    assert (target / "ukazka (2).zip").read_bytes() == PAYLOAD


async def test_name_from_url_without_content_disposition(db: Database, target: Path) -> None:
    server = FakeServer(filename=None)
    mgr = make_manager(db, server)
    item = mgr.add(["https://example.com/a/navod%20k%20pouziti.pdf"], None, target).added[0]
    d = await run_to_end(db, mgr, item)
    assert d.filename == "navod k pouziti.pdf"


async def test_interrupted_item_is_requeued_after_restart(db: Database, target: Path) -> None:
    server = FakeServer()
    mgr = make_manager(db, server)
    item = mgr.add([URL], None, target).added[0]
    db.update(item.id, status=Status.DOWNLOADING)  # simulace pádu serveru
    d = await run_to_end(db, mgr, item)
    assert d.status == Status.COMPLETED


async def test_stop_keeps_partial_file_and_next_start_resumes(db: Database, target: Path) -> None:
    server = FakeServer(chunk_delay=0.02)
    mgr = make_manager(db, server, persist_interval=0.0)
    item = mgr.add([URL], None, target).added[0]
    await mgr.start()
    await wait_for(lambda: server.sent >= 200_000)
    await mgr.stop()
    assert status_of(db, item) == Status.QUEUED
    assert part_path(target, item.id).stat().st_size >= 200_000

    server2 = FakeServer()
    mgr2 = make_manager(db, server2)
    d = await run_to_end(db, mgr2, item)
    assert d.status == Status.COMPLETED
    assert server2.requests[0].headers["range"].startswith("bytes=")
    assert (target / "ukazka.zip").read_bytes() == PAYLOAD


async def test_concurrency_limit(db: Database, target: Path) -> None:
    gate = asyncio.Event()
    server = FakeServer(gate=gate)
    mgr = make_manager(db, server, max_concurrent=2)
    items = mgr.add([f"https://example.com/{i}.bin" for i in range(3)], None, target).added
    await mgr.start()
    try:
        await wait_for(lambda: len(server.requests) == 2)
        await asyncio.sleep(0.1)
        assert len(server.requests) == 2
        assert status_of(db, items[2]) == Status.QUEUED
        gate.set()
        await wait_for(lambda: all(status_of(db, i) == Status.COMPLETED for i in items))
    finally:
        await mgr.stop()


async def test_add_validates_and_deduplicates(db: Database, target: Path) -> None:
    mgr = make_manager(db, FakeServer())
    result = mgr.add(["ftp://example.com/x", "nesmysl", URL, f"  {URL}  ", "", URL], None, target)
    assert [d.url for d in result.added] == [URL]
    assert [u for u, _ in result.rejected] == ["ftp://example.com/x", "nesmysl"]
