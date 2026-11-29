"""Kvalita z rozlišení v kartě náhledu a prostorový zvuk (vymyšlené názvy)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from downloader.app import create_app
from downloader.config import Settings
from downloader.links.rules import (
    Preferences,
    analyze,
    parse_link,
    quality_from_resolution,
    strip_noise,
)
from tests.helpers import setup_auth

FS = "https://fastshare.cz"


@pytest.mark.parametrize(
    ("w", "h", "quality"),
    [
        (3840, 2160, 2160),
        (3840, 1600, 2160),  # širokoúhlý 4K
        (2560, 1440, 1440),
        (1920, 1080, 1080),
        (1920, 800, 1080),  # širokoúhlý film 1080p
        (1440, 1080, 1080),  # HD 4:3 z náhledu
        (1280, 720, 720),
        (720, 544, 576),
        (720, 576, 576),
        (576, 432, 480),
        (640, 360, 480),
        (1080, 1920, 1080),  # na výšku
    ],
)
def test_quality_from_resolution(w: int, h: int, quality: int) -> None:
    assert quality_from_resolution(w, h) == quality


def card(title: str, res: str, size: str, extra: str = "") -> str:
    return f"HD 01:19:14 {res} {size} {extra} {title}".strip()


def test_resolution_from_card_beats_missing_name_info() -> None:
    title = "Ukázkový seriál S02E04 Konec velké šance mkv"
    p = parse_link(
        "0", f"{FS}/1/ukazkovy-serial-s02e04.mkv", title, card(title, "1440x1080", "1.3GB")
    )
    assert (p.quality, p.resolution, p.size_text) == (1080, "1440×1080", "1.3 GB")
    assert (p.season, p.episode) == (2, 4)
    assert p.title == "Ukázkový seriál"


def test_card_only_text_is_cleaned_for_title() -> None:
    raw = card("Ukázkový seriál S01E01 Smrt u jezera mkv", "720x544", "981MB")
    p = parse_link("0", f"{FS}/1/x.mkv", raw, raw)
    assert p.title == "Ukázkový seriál"
    assert p.label == "Ukázkový seriál S01E01 Smrt u jezera mkv"
    assert p.quality == 576


def test_strip_noise() -> None:
    assert strip_noise("HD 01:19:14 1440x1080 1.3GB Název S01E01") == "Název S01E01"
    assert strip_noise("58:44 981MB Film") == "Film"


@pytest.mark.parametrize(
    ("text", "audio", "surround"),
    [
        ("Film 1080p DD5.1", "5.1", True),
        ("Film 1080p AC3", "Dolby Digital", True),
        ("Film 2160p DTS-HD MA", "DTS", True),
        ("Film 7.1 Atmos", "Atmos", True),
        ("Film 6ch", "5.1", True),
        ("Film 1080p 2.0", "stereo", False),
        ("Film 1080p", None, False),
        ("Film verze 2005-1", None, False),  # rok, ne zvuk
    ],
)
def test_audio_detection(text: str, audio: str | None, surround: bool) -> None:
    p = parse_link("0", f"{FS}/1/x.mkv", text)
    assert (p.audio, p.surround) == (audio, surround)


def test_audio_in_filename() -> None:
    p = parse_link("0", f"{FS}/1/serial-s01e01-1080p-5-1.mkv", "")
    assert p.surround and p.audio == "5.1"


def test_surround_preferred_within_same_level() -> None:
    links = [
        (f"{FS}/1/x", "Seriál S01E01", card("x", "1920x1080", "2GB")),
        (f"{FS}/2/x", "Seriál S01E01 DD5.1", card("x", "1440x1080", "2GB")),
    ]
    by_id = {i.parsed.id: i for g in analyze(links) for i in g.items}
    assert by_id["1"].preselect and not by_id["0"].preselect

    # bez preference rozhoduje vyšší rozlišení / první verze
    by_id = {
        i.parsed.id: i for g in analyze(links, Preferences(prefer_surround=False)) for i in g.items
    }
    assert by_id["0"].preselect


def test_preferred_quality_beats_surround() -> None:
    links = [
        (f"{FS}/1/x", "Film 2160p stereo", None),
        (f"{FS}/2/x", "Film 1080p 5.1", None),
    ]
    by_id = {i.parsed.id: i for g in analyze(links) for i in g.items}
    assert by_id["0"].preselect and not by_id["1"].preselect


def test_episode_between_dashes() -> None:
    p = parse_link("0", f"{FS}/1/a.avi", "Ukázkový seriál - 04 - Konec velké šance - czdab avi")
    assert p.episode == 4 and p.title == "Ukázkový seriál"
    assert "dabing" in p.lang


def test_api_context_and_setting(tmp_path: Path) -> None:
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
        body = {
            "links": [
                {
                    "url": f"{FS}/1/x",
                    "text": "Seriál S01E01",
                    "context": card("x", "1440x1080", "1GB"),
                },
                {
                    "url": f"{FS}/2/x",
                    "text": "Seriál S01E01 AC3",
                    "context": card("x", "1440x1080", "1GB"),
                },
            ]
        }
        data = client.post("/api/links/analyze", json=body).json()
        assert data["preferences"]["prefer_surround"] is True
        items = {i["id"]: i for i in data["groups"][0]["items"]}
        assert items["0"]["resolution"] == "1440×1080" and items["0"]["quality"] == 1080
        assert items["1"]["preselect"] and items["1"]["audio"] == "Dolby Digital"

        r = client.put("/api/ai", json={"prefer_surround": False})
        assert r.json()["prefer_surround"] is False
        data = client.post("/api/links/analyze", json=body).json()
        items = {i["id"]: i for i in data["groups"][0]["items"]}
        assert items["0"]["preselect"] and not items["1"]["preselect"]
