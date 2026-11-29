"""Kontrola odkazů v dokumentaci (Markdown).

Ověří, že relativní odkazy `[text](cesta)` a `[text](cesta#kotva)` vedou na existující soubor
a případně na existující nadpis. Externí odkazy (http/https/mailto) se nekontrolují
(CI nemá spoléhat na cizí weby).

Použití:  python scripts/check_links.py [soubor.md ...]
          (bez argumentů: README, CHANGELOG a docs/)
"""

from __future__ import annotations

import io
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
CODE_FENCE = re.compile(r"^```")
HEADING = re.compile(r"^#{1,6}\s+(.*?)\s*#*\s*$")


def slug(heading: str) -> str:
    """Kotva nadpisu tak, jak ji tvoří GitHub (malá písmena, mezery → '-', bez interpunkce)."""
    text = re.sub(r"[`*_~]", "", heading).strip().lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def anchors(md: Path) -> set[str]:
    result: set[str] = set()
    in_code = False
    for line in md.read_text(encoding="utf-8").splitlines():
        if CODE_FENCE.match(line):
            in_code = not in_code
            continue
        if not in_code and (m := HEADING.match(line)):
            result.add(slug(m.group(1)))
    return result


def check_file(md: Path) -> list[str]:
    problems: list[str] = []
    in_code = False
    for lineno, line in enumerate(md.read_text(encoding="utf-8").splitlines(), start=1):
        if CODE_FENCE.match(line):
            in_code = not in_code
            continue
        if in_code:
            continue
        for target in LINK.findall(line):
            if re.match(r"^(https?:|mailto:|chrome:)", target):
                continue
            path_part, _, anchor = target.partition("#")
            dest = (md.parent / path_part).resolve() if path_part else md
            where = f"{md.relative_to(ROOT).as_posix()}:{lineno}"
            if not dest.exists():
                problems.append(f"{where}: neexistující cíl {target}")
            elif anchor and dest.suffix == ".md" and anchor not in anchors(dest):
                problems.append(f"{where}: nadpis #{anchor} v {path_part or md.name} neexistuje")
    return problems


def default_files() -> list[Path]:
    return [ROOT / "README.md", ROOT / "CHANGELOG.md", *sorted((ROOT / "docs").rglob("*.md"))]


def main(argv: list[str]) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    files = [Path(a).resolve() for a in argv] if argv else default_files()
    problems = [p for f in files for p in check_file(f)]
    for p in problems:
        print(p)
    if problems:
        print(f"\nNalezeno {len(problems)} rozbitých odkazů.")
        return 1
    print(f"OK – odkazy v {len(files)} souborech jsou v pořádku.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
