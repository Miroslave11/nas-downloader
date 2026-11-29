"""Historie: filtry, stránkování, znovu stáhnout a skrývání starých položek ve Frontě."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from downloader.app import create_app
from downloader.config import Settings
from downloader.db import Database
from downloader.models import Status
from tests.fake_server import FakeServer
from tests.helpers import setup_auth


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    database = Database(tmp_path / "downloader.db")
    yield database
    database.close()


def fill(db: Database) -> None:
    rows = [
        (
            "https://example.com/ukazka-dovolena.zip",
            "Petr",
            Status.COMPLETED,
            "2026-11-20T10:00:00+00:00",
        ),
        (
            "https://example.com/dovolena_100%.7z",
            "Jana",
            Status.COMPLETED,
            "2026-11-21T10:00:00+00:00",
        ),
        ("https://example.com/video.mp4", "Jana", Status.FAILED, "2026-11-22T10:00:00+00:00"),
        ("https://example.com/navod.pdf", "Petr", Status.CANCELED, "2026-11-23T10:00:00+00:00"),
        ("https://example.com/bezi.iso", "Petr", Status.DOWNLOADING, None),
    ]
    for url, user, status, finished in rows:
        d = db.add(url, "direct", "/data/stazene", user)
        db.update(d.id, status=status, filename=url.rsplit("/", 1)[1], finished_at=finished)


def test_history_filters(db: Database) -> None:
    fill(db)
    items, total = db.history()
    assert total == 4  # běžící tam není
    assert [d.filename for d in items][:2] == ["navod.pdf", "video.mp4"]  # nejnovější první
    assert db.history(query="dovol")[1] == 2
    assert db.history(query="100%")[1] == 1  # % se bere doslova
    assert db.history(query="a_d")[1] == 0  # _ není zástupný znak („ukazka-dovolena“)
    assert db.history(query="a_1")[1] == 1
    assert db.history(user="Jana")[1] == 2
    assert db.history(statuses=[Status.FAILED])[1] == 1
    page2, total = db.history(limit=3, offset=3)
    assert total == 4 and len(page2) == 1
    assert db.user_names() == ["Jana", "Petr"]


def test_history_api_redownload_and_queue_cutoff(tmp_path: Path) -> None:
    (tmp_path / "data" / "stazene").mkdir(parents=True)
    settings = Settings(
        env="dev",
        host="127.0.0.1",
        port=8080,
        config_dir=tmp_path / "config",
        data_dir=tmp_path / "data",
    )
    app = create_app(settings, client_factory=FakeServer().client, tick=0.02)
    with TestClient(app) as client:
        setup_auth(client, "Petr")
        db: Database = client.app.state.db  # type: ignore[attr-defined]
        target = client.app.state.targets.default()  # type: ignore[attr-defined]
        old = db.add("https://example.com/stary.zip", "direct", "/x", "Jana", target.id)
        db.update(
            old.id,
            status=Status.COMPLETED,
            filename="stary.zip",
            finished_at="2020-01-01T00:00:00+00:00",
        )
        fresh = db.add("https://example.com/novy.zip", "direct", "/x", "Jana", target.id)
        db.update(fresh.id, status=Status.FAILED, finished_at="2020-01-01T00:00:00+00:00")

        just_done = db.add("https://example.com/prave.zip", "direct", "/x", "Jana", target.id)
        db.update(just_done.id, status=Status.COMPLETED, filename="prave.zip")

        queue_ids = [i["id"] for i in client.get("/api/downloads").json()["items"]]
        assert old.id not in queue_ids  # starý hotový je jen v Historii
        assert just_done.id not in queue_ids  # i právě dokončený hned mizí z Fronty
        assert fresh.id in queue_ids  # chyba zůstává ve Frontě, dokud ji někdo nevyřeší

        h = client.get("/api/history", params={"status": "completed"}).json()
        assert h["total"] == 2
        assert {i["filename"] for i in h["items"]} == {"stary.zip", "prave.zip"}
        assert h["users"] == ["Jana"]
        assert client.get("/api/history", params={"per_page": 1000}).status_code == 422

        r = client.post(f"/api/history/{old.id}/redownload")
        assert r.status_code == 200
        new = r.json()["added"][0]
        assert new["url"] == "https://example.com/stary.zip"
        assert new["user"] == "Petr" and new["target_id"] == target.id
        assert client.post("/api/history/9999/redownload").status_code == 404
