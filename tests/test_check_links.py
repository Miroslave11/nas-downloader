import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_links
from check_links import check_file, slug


def test_slug_like_github() -> None:
    assert slug("8. Automatické aktualizace") == "8-automatické-aktualizace"
    assert slug("Zveřejnění repozitáře (jen na výslovné přání)") == (
        "zveřejnění-repozitáře-jen-na-výslovné-přání"
    )


def test_check_file(tmp_path: Path) -> None:
    import pytest

    mp = pytest.MonkeyPatch()
    mp.setattr(check_links, "ROOT", tmp_path)
    try:
        (tmp_path / "a.md").write_text("# Nadpis A\n\n## Druhý nadpis\n", encoding="utf-8")
        doc = tmp_path / "b.md"
        doc.write_text(
            "[ok](a.md) [kotva](a.md#druhý-nadpis) [web](https://example.com)\n"
            "[chybí](neni.md) [špatná kotva](a.md#neni)\n"
            "```\n[v kódu](neni-ani-tohle.md)\n```\n",
            encoding="utf-8",
        )
        problems = check_file(doc)
    finally:
        mp.undo()
    assert len(problems) == 2
    assert "neni.md" in problems[0] and "#neni" in problems[1]
