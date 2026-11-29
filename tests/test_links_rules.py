"""Pravidla pro hromadné odkazy – vymyšlené názvy, žádné skutečné soubory."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from downloader.app import create_app
from downloader.config import Settings
from downloader.links.rules import Preferences, analyze, normalize_url, parse_link
from downloader.models import Status
from tests.helpers import setup_auth

FS = "https://fastshare.cz"


@pytest.mark.parametrize(
    ("url", "text", "title", "season", "episode", "quality"),
    [
        (f"{FS}/1/x", "Ukázkový seriál S02E05 2160p CZ dabing", "Ukázkový seriál", 2, 5, 2160),
        (f"{FS}/2/ukazkovy.serial.s1e12.1080p.mkv", None, "Ukazkovy serial", 1, 12, 1080),
        (f"{FS}/3/ukazkovy-serial-2x03-720p.mkv", None, "Ukazkovy serial", 2, 3, 720),
        (f"{FS}/4/x", "Dokument – 2. série, díl 5", "Dokument", 2, 5, None),
        (f"{FS}/5/x", "Dokument díl 7 FullHD", "Dokument", None, 7, 1080),
        (f"{FS}/6/x", "Pohádka Part 3 4K", "Pohádka", None, 3, 2160),
        (f"{FS}/7/x", "Vymyšlený film (2023) 1080p CZ", "Vymyšlený film", None, None, 1080),
        (f"{FS}/8/vymysleny_film_2019_UHD.mkv", None, "Vymysleny film", None, None, 2160),
        (f"{FS}/9/x", "Starý film DVDRip", "Starý film", None, None, 480),
        (f"{FS}/10/x", "Jen název bez ničeho", "Jen název bez ničeho", None, None, None),
    ],
)
def test_parse_link(
    url: str,
    text: str | None,
    title: str,
    season: int | None,
    episode: int | None,
    quality: int | None,
) -> None:
    p = parse_link("0", url, text)
    assert (p.title, p.season, p.episode, p.quality) == (title, season, episode, quality)


def test_language_year_and_size() -> None:
    p = parse_link("0", f"{FS}/1/x", "Vymyšlený film 2021 2160p CZ tit – 18,4 GB")
    assert p.year == 2021
    assert "titulky" in p.lang and "cz" in p.lang
    assert p.size_text == "18,4 GB"
    d = parse_link("0", f"{FS}/1/x", "Seriál S01E01 1080p dabing")
    assert d.lang == ["dabing", "cz"]


def test_label_falls_back_to_filename() -> None:
    p = parse_link("0", f"{FS}/123/ukazka-s01e01.mkv", "")
    assert p.label == "ukazka-s01e01.mkv"
    assert parse_link("0", f"{FS}/123/ukazka.mkv", "Stáhnout").label == "Stáhnout"


def test_normalize_url() -> None:
    assert normalize_url("https://www.fastshare.cz/123/abc#x") == "fastshare:123"
    assert normalize_url("https://fastshare.cz/123/jiny-nazev/") == "fastshare:123"
    assert normalize_url("https://fastshare.cloud/0a1b2c") == "fastshare.cloud/0a1b2c"


def pick(groups: list, link_id: str) -> object:  # type: ignore[type-arg]
    return next(i for g in groups for i in g.items if i.parsed.id == link_id)


def test_series_grouping_and_preselect_4k() -> None:
    links = [
        (f"{FS}/1/x", "Ukázkový seriál S02E01 2160p CZ dabing"),
        (f"{FS}/2/x", "Ukázkový seriál S02E01 1080p"),
        (f"{FS}/3/x", "Ukázkový seriál S02E02 1080p"),
        (f"{FS}/4/x", "Ukázkový seriál S02E03 720p"),
        (f"{FS}/5/x", "Ukazkovy serial S01E09 1080p"),  # bez diakritiky = stejný seriál
    ]
    groups = analyze(links)
    titles = [g.title for g in groups]
    assert titles == ["Ukazkovy serial – série 1", "Ukázkový seriál – série 2"]
    s2 = groups[1]
    assert [i.parsed.id for i in s2.items] == ["0", "1", "2", "3"]  # podle dílu, 4K první
    e1_4k, e1_1080, e2, e3 = s2.items
    assert e1_4k.preselect and e1_4k.reason == "nejlepší verze"
    assert not e1_1080.preselect and e1_1080.reason == "jiná verze"
    assert e2.preselect  # jediná verze ≥ 1080p
    assert not e3.preselect and e3.reason == "pod 1080p"


def test_preferences_change_choice() -> None:
    links = [(f"{FS}/1/x", "Film 2160p"), (f"{FS}/2/x", "Film 1080p")]
    g = analyze(links, Preferences(quality_min=720, quality_prefer=1080))
    assert [i.preselect for i in g[0].items] == [False, True]  # preferuje 1080p
    g = analyze([(f"{FS}/3/x", "Film 720p")], Preferences(quality_min=720, quality_prefer=1080))
    assert g[0].items[0].preselect


def test_unknown_quality_only_when_alone() -> None:
    alone = analyze([(f"{FS}/1/x", "Seriál S01E01")])
    assert alone[0].items[0].preselect
    mixed = analyze([(f"{FS}/1/x", "Seriál S01E01"), (f"{FS}/2/x", "Seriál S01E01 1080p")])
    by_id = {i.parsed.id: i for i in mixed[0].items}
    assert by_id["1"].preselect and not by_id["0"].preselect


def test_czech_breaks_tie() -> None:
    g = analyze([(f"{FS}/1/x", "Film 1080p EN"), (f"{FS}/2/x", "Film 1080p CZ dabing")])
    by_id = {i.parsed.id: i for i in g[0].items}
    assert by_id["1"].preselect and not by_id["0"].preselect


def test_duplicates_and_already_downloaded() -> None:
    links = [
        (f"{FS}/1/x", "Seriál S01E01 1080p"),
        ("https://www.fastshare.cz/1/jiny#odkaz", "Stejný soubor znovu"),
        (f"{FS}/2/x", "Seriál S01E02 1080p"),
        (f"{FS}/3/x", "Seriál S01E03 1080p"),
    ]
    already = {"fastshare:2": "downloaded", "fastshare:3": "queued"}
    groups = analyze(links, already=already)
    assert len(groups) == 1  # duplicita je ve skupině originálu
    by_id = {i.parsed.id: i for i in groups[0].items}
    assert by_id["0"].preselect
    assert by_id["1"].duplicate_of == "0" and not by_id["1"].preselect
    assert by_id["1"].reason == "duplicita"
    assert by_id["2"].reason == "už staženo" and not by_id["2"].preselect
    assert by_id["3"].reason == "už ve frontě" and not by_id["3"].preselect


def test_api_analyze(tmp_path: Path) -> None:
    (tmp_path / "data").mkdir()
    settings = Settings(
        env="dev",
        host="127.0.0.1",
        port=8080,
        config_dir=tmp_path / "config",
        data_dir=tmp_path / "data",
    )
    with TestClient(create_app(settings)) as client:
        setup_auth(client)
        db = client.app.state.db  # type: ignore[attr-defined]
        d = db.add(f"{FS}/1/stazeny", "fastshare", "/x", "Jana")
        db.update(d.id, status=Status.COMPLETED)
        body = {
            "page_title": "Ukázková stránka",
            "links": [
                {"url": f"{FS}/1/x", "text": "Film 1080p"},
                {"url": f"{FS}/2/x", "text": "Film 2160p"},
                {"url": "https://example.com/soubor.zip", "text": "jiný hosting"},
            ],
        }
        r = client.post("/api/links/analyze", json=body)
        assert r.status_code == 200
        data = r.json()
        assert data["source"] == "rules" and data["total"] == 2 and data["ignored"] == 1
        items = data["groups"][0]["items"]
        assert [(i["id"], i["preselect"], i["already"]) for i in items] == [
            ("1", True, None),
            ("0", False, "downloaded"),
        ]
        assert client.post("/api/links/analyze", json={"links": []}).status_code == 422
        client.cookies.clear()
        assert client.post("/api/links/analyze", json=body).status_code == 401
