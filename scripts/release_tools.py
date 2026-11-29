"""Nástroje pro vydání: kontrola verzí, výřez changelogu, příprava nové verze.

python scripts/release_tools.py check [vX.Y.Z]   – verze serveru = doplňku (= tagu)
python scripts/release_tools.py notes X.Y.Z      – vypíše sekci changelogu pro release
python scripts/release_tools.py bump X.Y.Z       – nastaví verzi všude a přesune
                                                   „Unreleased“ do nové sekce s datem
"""

from __future__ import annotations

import io
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INIT = ROOT / "src" / "downloader" / "__init__.py"
MANIFEST = ROOT / "extension" / "manifest.json"
PACKAGE = ROOT / "extension" / "package.json"
CHANGELOG = ROOT / "CHANGELOG.md"

SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
_INIT_VERSION = re.compile(r'__version__ = "([^"]+)"')


class ReleaseError(Exception):
    pass


def versions(root: Path = ROOT) -> dict[str, str]:
    init = _INIT_VERSION.search((root / "src/downloader/__init__.py").read_text(encoding="utf-8"))
    manifest = json.loads((root / "extension/manifest.json").read_text(encoding="utf-8"))
    package = json.loads((root / "extension/package.json").read_text(encoding="utf-8"))
    web = root / "src/downloader/web/VERSION"
    return {
        "server": init.group(1) if init else "?",
        "web/VERSION": web.read_text(encoding="utf-8").strip() if web.exists() else "?",
        "extension": str(manifest.get("version")),
        "extension package.json": str(package.get("version")),
    }


def check(tag: str | None = None, root: Path = ROOT) -> str:
    v = versions(root)
    if len(set(v.values())) != 1:
        raise ReleaseError(f"Verze se liší: {v}")
    version = v["server"]
    if not SEMVER.match(version):
        raise ReleaseError(f"Verze {version} není ve tvaru X.Y.Z")
    if tag is not None and tag.removeprefix("v") != version:
        raise ReleaseError(f"Tag {tag} neodpovídá verzi v kódu {version}")
    return version


def notes(version: str, changelog: str) -> str:
    """Text sekce `## [X.Y.Z]` z changelogu (bez nadpisu)."""
    pattern = re.compile(
        rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|\Z)", re.MULTILINE | re.DOTALL
    )
    m = pattern.search(changelog)
    if not m or not m.group(1).strip():
        raise ReleaseError(f"V CHANGELOG.md chybí sekce [{version}]")
    return m.group(1).strip() + "\n"


def bump_changelog(changelog: str, version: str, today: date) -> str:
    head = "## [Unreleased]"
    if head not in changelog:
        raise ReleaseError("V CHANGELOG.md chybí sekce [Unreleased]")
    if f"## [{version}]" in changelog:
        raise ReleaseError(f"Verze {version} už v changelogu je")
    return changelog.replace(head, f"{head}\n\n## [{version}] – {today.isoformat()}", 1)


def bump(version: str, root: Path = ROOT, today: date | None = None) -> None:
    if not SEMVER.match(version):
        raise ReleaseError("Verze musí být ve tvaru X.Y.Z")
    init = root / "src/downloader/__init__.py"
    init.write_text(
        _INIT_VERSION.sub(f'__version__ = "{version}"', init.read_text(encoding="utf-8")),
        encoding="utf-8",
        newline="\n",
    )
    web_version = root / "src/downloader/web/VERSION"
    web_version.write_text(f"{version}\n", encoding="utf-8", newline="\n")
    for f in (root / "extension/manifest.json", root / "extension/package.json"):
        data = json.loads(f.read_text(encoding="utf-8"))
        data["version"] = version
        f.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
    cl = root / "CHANGELOG.md"
    cl.write_text(
        bump_changelog(cl.read_text(encoding="utf-8"), version, today or date.today()),
        encoding="utf-8",
        newline="\n",
    )


def main(argv: list[str]) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    if not argv:
        print(__doc__)
        return 2
    cmd, *rest = argv
    try:
        if cmd == "check":
            print(check(rest[0] if rest else None))
        elif cmd == "notes" and rest:
            sys.stdout.write(notes(rest[0], CHANGELOG.read_text(encoding="utf-8")))
        elif cmd == "bump" and rest:
            bump(rest[0])
            print(
                f"Verze nastavena na {rest[0]} – zkontroluj CHANGELOG.md,"
                f" commitni a otaguj v{rest[0]}"
            )
        else:
            print(__doc__)
            return 2
    except ReleaseError as exc:
        print(f"CHYBA: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
