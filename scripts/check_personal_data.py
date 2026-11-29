"""Kontrola, že v repozitáři nejsou osobní údaje ani tajné údaje.

Prochází soubory sledované gitem (nebo zadané cesty) a hledá:
e-maily mimo ukázkové domény, cesty k uživatelským profilům Windows,
telefonní čísla, rodná čísla, čísla účtů a IBAN, adresy v domácí síti
a tokeny GitHubu.

Volitelný soubor `.personal-denylist` (je v .gitignore, nikdy se necommituje)
může obsahovat vlastní výrazy (jméno, název NAS, …), každý na jednom řádku.

Řádek lze výjimečně povolit komentářem `privacy-scan: ignore`.

Použití:  python scripts/check_personal_data.py [cesta ...]
Návratový kód 1 = nalezen problém.
"""

from __future__ import annotations

import io
import re
import subprocess
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

ALLOWED_EMAIL_DOMAINS = (
    "example.com",
    "example.org",
    "example.net",
    "users.noreply.github.com",
    "local",  # ssh uzivatel@nazev-nas.local v návodech – není to e-mail
)

PATTERNS: dict[str, re.Pattern[str]] = {
    "e-mail": re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+\.)+[A-Za-z]{2,}"),
    "cesta k profilu Windows": re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+", re.IGNORECASE),
    "telefon": re.compile(r"\+420[ ]?\d{3}[ ]?\d{3}[ ]?\d{3}\b"),
    "rodné číslo / číslo účtu": re.compile(r"(?<![\d/.-])(\d{1,6}-)?\d{6,10}/\d{4}(?![\d/])"),
    "IBAN": re.compile(r"\bCZ\d{2}[ ]?\d{4}[ ]?\d{4}[ ]?\d{4}[ ]?\d{4}[ ]?\d{4}\b"),
    "IP adresa v domácí síti": re.compile(r"\b192\.168\.\d{1,3}\.\d{1,3}\b"),
    "token GitHubu": re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b"),
}

IGNORE_MARKER = "privacy-scan: ignore"
DENYLIST_FILE = ".personal-denylist"
BINARY_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".zip", ".woff", ".woff2", ".db"}


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    kind: str
    text: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.kind}: {self.text}"


def _email_allowed(match: str) -> bool:
    domain = match.rsplit("@", 1)[-1].lower()
    return any(domain == d or domain.endswith("." + d) for d in ALLOWED_EMAIL_DOMAINS)


def scan_text(path: str, text: str, denylist: Iterable[str] = ()) -> Iterator[Finding]:
    deny = [d.lower() for d in denylist if d]
    for lineno, line in enumerate(text.splitlines(), start=1):
        if IGNORE_MARKER in line:
            continue
        for kind, pattern in PATTERNS.items():
            for m in pattern.finditer(line):
                if kind == "e-mail" and _email_allowed(m.group(0)):
                    continue
                yield Finding(path, lineno, kind, m.group(0))
        lower = line.lower()
        for word in deny:
            if word in lower:
                yield Finding(path, lineno, "výraz z .personal-denylist", word)


def tracked_files(root: Path) -> list[Path]:
    try:
        out = subprocess.run(
            ["git", "ls-files", "-z"],  # noqa: S607
            cwd=root,
            check=True,
            capture_output=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        skip = {".git", ".venv", "venv", "node_modules", "__pycache__", ".mypy_cache"}
        return [p for p in root.rglob("*") if p.is_file() and not skip.intersection(p.parts)]
    return [root / p for p in out.decode().split("\0") if p]


def load_denylist(root: Path) -> list[str]:
    f = root / DENYLIST_FILE
    if not f.is_file():
        return []
    lines = f.read_text(encoding="utf-8").splitlines()
    return [ln.strip() for ln in lines if ln.strip() and not ln.startswith("#")]


def scan_history(root: Path, denylist: Iterable[str] = ()) -> tuple[list[Finding], int]:
    """Projde přidané řádky ve všech commitech (`git log -p --all`)."""
    out = subprocess.run(
        ["git", "log", "-p", "--all", "--no-color", "--format=@@commit %h"],  # noqa: S607
        cwd=root,
        check=True,
        capture_output=True,
    ).stdout.decode("utf-8", errors="replace")
    findings: list[Finding] = []
    commit, path, commits = "?", "?", 0
    deny = list(denylist)
    for line in out.splitlines():
        if line.startswith("@@commit "):
            commit, commits = line.split(" ", 1)[1], commits + 1
        elif line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else line[4:]
        elif line.startswith("+") and not line.startswith("+++"):
            if Path(path).suffix.lower() in BINARY_SUFFIXES:
                continue
            for f in scan_text(f"{commit}:{path}", line[1:], deny):
                findings.append(Finding(f.path, 0, f.kind, f.text))
    return findings, commits


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8")
    root = Path.cwd()
    if argv[:1] == ["--history"]:
        found, commits = scan_history(root, load_denylist(root))
        for finding in found:
            print(finding)
        if found:
            print(f"\nV historii nalezeno {len(found)} možných osobních údajů.", file=sys.stderr)
            return 1
        print(f"OK – historie ({commits} commitů) neobsahuje osobní údaje.")
        return 0
    files = [Path(a) for a in argv] if argv else tracked_files(root)
    denylist = load_denylist(root)
    findings: list[Finding] = []
    for f in files:
        if f.suffix.lower() in BINARY_SUFFIXES or f.name == DENYLIST_FILE:
            continue
        try:
            text = f.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        rel = f.relative_to(root).as_posix() if f.is_absolute() else f.as_posix()
        findings.extend(scan_text(rel, text, denylist))
    for finding in findings:
        print(finding)
    if findings:
        print(f"\nNalezeno {len(findings)} možných osobních/tajných údajů.", file=sys.stderr)
        return 1
    print(f"OK – zkontrolováno {len(files)} souborů, žádné osobní údaje.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
