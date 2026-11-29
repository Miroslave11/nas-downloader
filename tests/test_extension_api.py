"""Server nabízí doplněk do Chrome ke stažení."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from downloader.app import create_app
from downloader.config import Settings

REPO_EXTENSION = Path(__file__).resolve().parents[1] / "extension"


def make_client(tmp_path: Path, ext_dir: Path) -> TestClient:
    settings = Settings(
        env="dev",
        host="127.0.0.1",
        port=8080,
        config_dir=tmp_path / "config",
        data_dir=tmp_path / "data",
        extension_dir=ext_dir,
    )
    return TestClient(create_app(settings))


def test_info_and_zip_from_repo_extension(tmp_path: Path) -> None:
    manifest = json.loads((REPO_EXTENSION / "manifest.json").read_text(encoding="utf-8"))
    with make_client(tmp_path, REPO_EXTENSION) as client:
        info = client.get("/api/extension").json()  # veřejné, bez přihlášení
        assert info == {"version": manifest["version"], "available": True}
        r = client.get("/api/extension/download")
    assert r.status_code == 200
    assert f"nas-downloader-extension-{manifest['version']}.zip" in r.headers["content-disposition"]
    names = zipfile.ZipFile(io.BytesIO(r.content)).namelist()
    assert "manifest.json" in names
    assert "src/background.js" in names and "icons/icon-128.png" in names
    assert not any(n.startswith(("test/", "node_modules/")) or "package" in n for n in names)


def test_missing_extension(tmp_path: Path) -> None:
    with make_client(tmp_path, tmp_path / "neni") as client:
        assert client.get("/api/extension").json() == {"version": None, "available": False}
        assert client.get("/api/extension/download").status_code == 404
