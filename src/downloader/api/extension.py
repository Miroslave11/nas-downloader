"""Doplněk do Chrome: verze a stažení zipu přímo ze serveru (veřejné, bez tajných údajů)."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from downloader.api.deps import get_settings
from downloader.config import Settings

router = APIRouter(prefix="/api/extension")

SettingsDep = Annotated[Settings, Depends(get_settings)]

#: co patří do zipu doplňku (vše ostatní – testy, node_modules – se vynechá)
INCLUDE = ("manifest.json", "src", "icons")


def extension_version(ext_dir: Path) -> str | None:
    try:
        manifest = json.loads((ext_dir / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    version = manifest.get("version")
    return str(version) if version else None


def build_zip(ext_dir: Path) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in INCLUDE:
            path = ext_dir / name
            files = [path] if path.is_file() else sorted(p for p in path.rglob("*") if p.is_file())
            for f in files:
                zf.write(f, f.relative_to(ext_dir).as_posix())
    return buf.getvalue()


@router.get("")
def info(settings: SettingsDep) -> dict[str, Any]:
    version = extension_version(settings.extension_dir)
    return {"version": version, "available": version is not None}


@router.get("/download")
def download(settings: SettingsDep) -> Response:
    version = extension_version(settings.extension_dir)
    if version is None:
        raise HTTPException(status_code=404, detail="Doplněk není na serveru k dispozici")
    return Response(
        build_zip(settings.extension_dir),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="nas-downloader-extension-{version}.zip"'
        },
    )
