"""Podrobnosti ze stránek souborů (vymyšlené HTML napodobující strukturu stránky)."""

from __future__ import annotations

from pathlib import Path

import httpx2
from fastapi.testclient import TestClient

from downloader.app import create_app
from downloader.config import Settings
from downloader.hosts.fastshare import FastsharePlugin
from downloader.links.details import (
    DetailsCache,
    FileDetails,
    apply_details,
    fetch_details,
    parse_details,
)
from downloader.links.rules import Preferences, group_items, prepare_items
from tests.helpers import setup_auth

FS = "https://fastshare.cz"


def page(
    *,
    res: str = "1920x1080",
    audio: list[tuple[int, str]] | None = None,
    score: str | None = None,
    comments: int = 0,
    title: str = "Ukázka.mkv",
    czech: bool = True,
) -> str:
    """Vymyšlená stránka souboru se stejnými značkami, jaké používá web."""
    audio = audio if audio is not None else [(2, "stereo")]
    lab_res, lab_len, lab_ch, lab_codec = (
        ("Rozlišení", "Délka", "Počet kanálů", "Kodek")
        if czech
        else ("Resolution", "Duration", "Channels", "Codec")
    )
    cols = "".join(
        f'<div class="vf-tech-col"><b>Audio:</b><br>{lab_codec}: AAC<br>'
        f"{lab_ch}: {ch}<br>Layout: {layout}<br></div>"
        for ch, layout in audio
    )
    score_html = f'<span class="vn" id="score_video">{score}</span>' if score else ""
    comments_html = (
        "".join(
            f'<div class="cv"><div class="cv-head"><span class="cv-name">Host {n}</span></div>'
            f"<p>Text</p></div>"
            for n in range(comments)
        )
        or '<div class="cv-empty">Žádné komentáře.</div>'
    )
    return (
        f'<html><h1 title="{title}" class="section_title video_title">{title}</h1>'
        f'<div class="vf-resdur"> {lab_res}: {res}<br> {lab_len}:  1:02:03<br></div>'
        f'<div class="vf-tech"><div class="vf-tech-col"><b>Video:</b><br>{lab_codec}: HEVC<br>'
        f"</div>{cols}</div>"
        f'<div class="footer-rating">{score_html}</div>'
        f'<form><div class="fs-comments-list">{comments_html}</div></form>'
        '<div class="cv">mimo seznam komentářů</div></html>'
    )


def test_parse_stereo_page() -> None:
    d = parse_details(page(res="720x404"))
    assert (d.width, d.height, d.duration) == (720, 404, "1:02:03")
    assert (d.video_codec, d.audio_codec, d.channels, d.layout) == ("HEVC", "AAC", 2, "stereo")
    assert d.surround is False and d.audio == "stereo"
    assert d.score is None and d.comments == 0
    assert d.title == "Ukázka.mkv"


def test_parse_surround_best_track_and_english_labels() -> None:
    d = parse_details(page(audio=[(2, "stereo"), (6, "5.1(side)")], czech=False))
    assert d.audio_tracks == 2 and d.channels == 6
    assert d.surround is True and d.audio == "5.1"
    assert d.duration == "1:02:03" and d.resolution == "1920×1080"


def test_parse_score_and_comments() -> None:
    d = parse_details(page(score="+12", comments=3))
    assert d.score == 12 and d.comments == 3
    assert parse_details(page(score="-2")).score == -2


def test_parse_unknown_page() -> None:
    d = parse_details("<html><p>Nic tu není</p></html>")
    assert d == FileDetails()
    assert d.surround is None and d.audio is None and d.resolution is None


def test_channel_count_without_layout() -> None:
    assert FileDetails(channels=8).audio == "7.1"
    assert FileDetails(channels=1).surround is False
    assert FileDetails(channels=4).audio == "4 kanálů"


def test_details_override_name_guess_and_drive_preselect() -> None:
    links = [
        (f"{FS}/1/serial-s01e01-1080p.mkv", "Seriál S01E01 1080p", None),
        (f"{FS}/2/serial-s01e01-1080p-cz.mkv", "Seriál S01E01 1080p CZ", None),
    ]
    items = prepare_items(links)
    details = {
        "fastshare:1": parse_details(page(audio=[(6, "5.1")])),
        "fastshare:2": parse_details(page(res="1280x720")),
    }
    assert apply_details(items, details) == 2
    a, b = (i.parsed for i in items)
    assert (a.audio, a.surround, a.quality) == ("5.1", True, 1080)
    assert (b.audio, b.surround, b.quality, b.resolution) == ("stereo", False, 720, "1280×720")
    assert a.page_url == "https://fastshare.cloud/1/serial-s01e01-1080p.mkv"
    groups = group_items(items, Preferences())
    chosen = [i.parsed.id for g in groups for i in g.items if i.preselect]
    assert chosen == ["0"]
    out = groups[0].items[0].to_dict()
    assert str(out["page_url"]).startswith("https://fastshare.cloud/")
    assert isinstance(out["details"], dict) and out["details"]["audio"] == "5.1"


def test_cache_expiry_and_lookup() -> None:
    cache = DetailsCache(ttl=60)
    cache.put("fastshare:1", FileDetails(channels=2))
    assert cache.lookup([f"{FS}/1/a", f"{FS}/2/b"]).keys() == {"fastshare:1"}
    expired = DetailsCache(ttl=-1)
    expired.put("fastshare:1", FileDetails())
    assert expired.get("fastshare:1") is None


class FakeSite:
    def __init__(self) -> None:
        self.requests: list[str] = []

    async def handler(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(str(request.url))
        if request.url.host != "fastshare.cloud":
            return httpx2.Response(200, html='<meta http-equiv="refresh" content="0">')
        if request.url.path.startswith("/404/"):
            return httpx2.Response(404)
        if request.url.path.startswith("/500/"):
            return httpx2.Response(500)
        surround = "surround" in request.url.path
        return httpx2.Response(
            200, html=page(audio=[(6, "5.1")] if surround else [(2, "stereo")], comments=1)
        )

    def client(self) -> httpx2.AsyncClient:
        return httpx2.AsyncClient(transport=httpx2.MockTransport(self.handler))


async def test_fetch_details_counts_and_limits() -> None:
    site = FakeSite()
    cache = DetailsCache()
    plugin = FastsharePlugin(lambda: None)  # bez účtu – stránka souboru je veřejná
    urls = [f"{FS}/1/a", f"{FS}/1/a#znovu", f"{FS}/404/x", f"{FS}/500/y", f"{FS}/3/c"]
    report = await fetch_details(urls, plugin, site.client, cache, limit=3)
    assert (report.loaded, report.failed, report.skipped, report.cached) == (1, 2, 1, 0)
    assert all(u.startswith("https://fastshare.cloud/") for u in site.requests)
    again = await fetch_details(urls, plugin, site.client, cache, limit=10)
    assert (again.cached, again.loaded) == (1, 1)  # /1/ z mezipaměti, /3/ nově


def test_api_details_endpoint(tmp_path: Path) -> None:
    site = FakeSite()
    (tmp_path / "data").mkdir()
    settings = Settings(
        env="dev",
        host="127.0.0.1",
        port=8080,
        config_dir=tmp_path / "config",
        data_dir=tmp_path / "data",
    )
    body = {
        "links": [
            {"url": f"{FS}/1/serial-s01e01.mkv", "text": "Seriál S01E01 1080p"},
            {"url": f"{FS}/2/serial-s01e01-surround.mkv", "text": "Seriál S01E01 1080p"},
            {"url": "https://example.com/x.zip", "text": "Jiný hosting"},
        ]
    }
    with TestClient(create_app(settings, client_factory=site.client)) as client:
        setup_auth(client)
        first = client.post("/api/links/analyze", json=body).json()
        assert first["with_details"] == 0
        assert first["groups"][0]["items"][0]["details"] is None

        data = client.post("/api/links/details", json=body).json()
        assert data["details"] == {"loaded": 2, "cached": 0, "failed": 0, "skipped": 0}
        assert data["with_details"] == 2 and data["ignored"] == 1
        items = {i["id"]: i for i in data["groups"][0]["items"]}
        assert items["1"]["preselect"] and items["1"]["audio"] == "5.1"
        assert items["0"]["audio"] == "stereo" and items["0"]["details"]["comments"] == 1

        # další rozbor (třeba po znovuotevření okna) použije mezipaměť bez stahování
        count = len(site.requests)
        again = client.post("/api/links/analyze", json=body).json()
        assert again["with_details"] == 2 and len(site.requests) == count

        empty = {"links": [{"url": "https://example.com/x.zip"}]}
        assert client.post("/api/links/details", json=empty).status_code == 422
