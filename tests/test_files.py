from pathlib import Path

import pytest

from downloader.files import (
    filename_from_content_disposition,
    filename_from_url,
    is_valid_http_url,
    sanitize_filename,
    unique_path,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("ukazka.zip", "ukazka.zip"),
        ("../../etc/passwd", "passwd"),
        (r"C:\Windows\system.ini", "system.ini"),
        ('zly:nazev?"*.txt', "zly_nazev___.txt"),
        ("  tecky na konci...  ", "tecky na konci"),
        ("CON.txt", "_CON.txt"),
        ("", "soubor-1"),
        (None, "soubor-1"),
        ("...", "soubor-1"),
    ],
)
def test_sanitize_filename(raw: str | None, expected: str) -> None:
    assert sanitize_filename(raw, "soubor-1") == expected


def test_sanitize_keeps_extension_when_too_long() -> None:
    name = sanitize_filename("a" * 300 + ".mkv", "x")
    assert len(name) <= 200
    assert name.endswith(".mkv")


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ('attachment; filename="ukazka.zip"', "ukazka.zip"),
        ("attachment; filename=jednoduchy.pdf", "jednoduchy.pdf"),
        ("attachment; filename*=UTF-8''p%C5%99%C3%ADli%C5%A1.zip", "příliš.zip"),
        ('attachment; filename="P\u00c5\u0099\u00c3\u00adli\u00c5\u00a1.zip"', "Příliš.zip"),
        ("inline", None),
        (None, None),
    ],
)
def test_content_disposition(header: str | None, expected: str | None) -> None:
    assert filename_from_content_disposition(header) == expected


def test_filename_from_url() -> None:
    assert filename_from_url("https://example.com/a/b%20c.zip?x=1") == "b c.zip"
    assert filename_from_url("https://example.com/") is None


def test_unique_path(tmp_path: Path) -> None:
    (tmp_path / "a.zip").write_text("x")
    (tmp_path / "a (2).zip").write_text("x")
    (tmp_path / "zaloha.tar.gz").write_text("x")
    assert unique_path(tmp_path, "a.zip").name == "a (3).zip"
    assert unique_path(tmp_path, "b.zip").name == "b.zip"
    assert unique_path(tmp_path, "zaloha.tar.gz").name == "zaloha (2).tar.gz"


@pytest.mark.parametrize(
    ("url", "ok"),
    [
        ("https://example.com/x", True),
        ("http://example.com", True),
        ("ftp://example.com/x", False),
        ("example.com/x", False),
        ("https://", False),
        ("javascript:alert(1)", False),
    ],
)
def test_is_valid_http_url(url: str, ok: bool) -> None:
    assert is_valid_http_url(url) is ok
