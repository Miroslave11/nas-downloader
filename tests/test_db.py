from pathlib import Path

import pytest

from downloader.db import MIGRATIONS, Database
from downloader.models import Status


def test_migrations_and_crud(tmp_path: Path) -> None:
    db = Database(tmp_path / "x" / "downloader.db")
    assert db.schema_version == len(MIGRATIONS)
    d = db.add("https://example.com/a", "direct", "/data/stazene", "Jana")
    assert d.status == Status.QUEUED
    assert d.size_done == 0
    db.update(d.id, status=Status.DOWNLOADING, size_done=10)
    got = db.get(d.id)
    assert got is not None and got.status == Status.DOWNLOADING and got.size_done == 10
    assert db.reset_interrupted() == 1
    assert [q.id for q in db.queued()] == [d.id]
    assert db.queued(exclude=[d.id]) == []
    db.delete(d.id)
    assert db.get(d.id) is None
    db.close()


def test_update_rejects_unknown_columns(tmp_path: Path) -> None:
    db = Database(tmp_path / "downloader.db")
    d = db.add("https://example.com/a", "direct", "/data", None)
    with pytest.raises(ValueError, match="Neznámé"):
        db.update(d.id, url="https://jinam.example.com")
    db.close()


def test_reopen_keeps_data(tmp_path: Path) -> None:
    path = tmp_path / "downloader.db"
    db = Database(path)
    db.add("https://example.com/a", "direct", "/data", None)
    db.close()
    db2 = Database(path)
    assert len(db2.all()) == 1
    assert db2.schema_version == len(MIGRATIONS)
    db2.close()
