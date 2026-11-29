"""Testy skeneru osobních dat. Ukázkové hodnoty se skládají za běhu,
aby samotný testovací soubor skenerem prošel."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from check_personal_data import scan_text


def kinds(text: str, denylist: tuple[str, ...] = ()) -> list[str]:
    return [f.kind for f in scan_text("x.md", text, denylist)]


def test_clean_text_passes() -> None:
    assert kinds("Uživatel uzivatel@example.com, server http://nas.local:8080") == []


def test_real_email_is_found() -> None:
    assert kinds("kontakt: jan.novak" + "@" + "seznam.cz") == ["e-mail"]


def test_windows_profile_path_is_found() -> None:
    assert kinds("C:" + r"\Users\jan\Downloads") == ["cesta k profilu Windows"]
    assert kinds("C:" + "/Users/jan") == ["cesta k profilu Windows"]


def test_phone_birth_number_and_lan_ip() -> None:
    assert kinds("+420 " + "777 123 456") == ["telefon"]
    assert kinds("RČ 850101" + "/1234") == ["rodné číslo / číslo účtu"]
    assert kinds("NAS na 192." + "168.1.20") == ["IP adresa v domácí síti"]


def test_github_token_is_found() -> None:
    assert kinds("token=" + "ghp_" + "a" * 36) == ["token GitHubu"]


def test_ignore_marker_and_denylist() -> None:
    assert kinds("+420 " + "777 123 456  # privacy-scan: ignore") == []
    assert kinds("Můj NAS se jmenuje Tajny-NAS", ("tajny-nas",)) == ["výraz z .personal-denylist"]


def test_dates_and_versions_are_not_flagged() -> None:
    assert kinds("vydáno 27. 11. 2026, verze 1.2.3, soubor 2024/2025") == []
