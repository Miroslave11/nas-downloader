import json
import shutil
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from release_tools import ReleaseError, bump, check, notes

ROOT = Path(__file__).resolve().parents[1]

CHANGELOG = """# Changelog

## [Unreleased]

### Přidáno
- novinka

## [0.2.0] – 2026-11-20

### Přidáno
- starší věc
"""


def test_repo_versions_are_consistent() -> None:
    check()  # server, doplněk i package.json mají stejnou verzi


def test_notes_extracts_section() -> None:
    assert notes("0.2.0", CHANGELOG) == "### Přidáno\n- starší věc\n"
    with pytest.raises(ReleaseError):
        notes("9.9.9", CHANGELOG)


def test_bump_sets_versions_and_changelog(tmp_path: Path) -> None:
    for rel in (
        "src/downloader/__init__.py",
        "src/downloader/web/VERSION",
        "extension/manifest.json",
        "extension/package.json",
    ):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp_path / rel)
    (tmp_path / "CHANGELOG.md").write_text(CHANGELOG, encoding="utf-8")

    bump("1.2.3", tmp_path, today=date(2026, 12, 1))

    assert check("v1.2.3", tmp_path) == "1.2.3"
    manifest = json.loads((tmp_path / "extension/manifest.json").read_text(encoding="utf-8"))
    assert manifest["version"] == "1.2.3"
    cl = (tmp_path / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## [Unreleased]\n\n## [1.2.3] – 2026-12-01\n\n### Přidáno\n- novinka" in cl
    assert notes("1.2.3", cl).startswith("### Přidáno\n- novinka")
    with pytest.raises(ReleaseError, match="neodpovídá"):
        check("v1.2.4", tmp_path)
    with pytest.raises(ReleaseError):
        bump("1.2.3", tmp_path)  # stejná verze podruhé
    with pytest.raises(ReleaseError):
        bump("1.2", tmp_path)
