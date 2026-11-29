"""Podrobnosti souborů ze stránek Fastshare: rozlišení, zvuk, hodnocení, komentáře.

Stránka souboru je veřejná a obsahuje technické údaje (stejné jako náhled v katalogu
a k tomu zvukovou stopu). Čte se jen na vyžádání z okna výběru, s omezenou souběžností
a s mezipamětí, aby se Fastshare zbytečně nezatěžoval.
"""

from __future__ import annotations

import asyncio
import html
import re
import time
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass

import httpx2

from downloader.hosts.base import DownloadError
from downloader.hosts.fastshare import FastsharePlugin, canonical_url
from downloader.links.rules import RESOLUTION, Item, normalize_url, quality_from_resolution

MAX_PAGES = 200  # nejvýš tolik stránek na jedno okno výběru
CONCURRENCY = 4
PAGE_TIMEOUT = 20.0
CACHE_TTL = 12 * 3600
CACHE_MAX = 5000

_TAGS = re.compile(r"<[^>]+>")
_SPACES = re.compile(r"\s+")
_BLOCK = r'<div class="{cls}">(.*?)</div>'
RESDUR = re.compile(_BLOCK.format(cls="vf-resdur"), re.S | re.I)
TECH_COL = re.compile(_BLOCK.format(cls="vf-tech-col"), re.S | re.I)
TRACKS = re.compile(_BLOCK.format(cls="vf-tracks"), re.S | re.I)
DURATION = re.compile(r"(?<![0-9])(\d{1,2}:\d{2}(?::\d{2})?)(?![0-9])")
CODEC = re.compile(r"(?:Kodek|Codec)\s*:\s*([^<\n]+)", re.I)
CHANNELS = re.compile(r"(?:kanál\w*|channels?)\s*:\s*(\d{1,2})", re.I)
LAYOUT = re.compile(r"Layout\s*:\s*([^<\n]+)", re.I)
SCORE = re.compile(r'id="score_video"[^>]*>\s*([+-]?\d+)\s*<', re.I)
COMMENTS_LIST = re.compile(r'<div class="fs-comments-list">(.*?)(?:</form>|$)', re.S | re.I)
COMMENT = re.compile(r'class="cv(?:\s[^"]*)?"', re.I)
TITLE = re.compile(r'<h[12] title="([^"]+)" class="section_title', re.I)
SURROUND_LAYOUT = re.compile(r"(?<![0-9])[5-9]\.[0-2](?![0-9])")

_CHANNEL_NAMES = {1: "mono", 2: "stereo", 3: "2.1", 6: "5.1", 7: "6.1", 8: "7.1"}


def _text(fragment: str) -> str:
    return _SPACES.sub(" ", html.unescape(_TAGS.sub(" ", fragment))).strip()


@dataclass
class FileDetails:
    width: int | None = None
    height: int | None = None
    duration: str | None = None
    video_codec: str | None = None
    audio_codec: str | None = None
    channels: int | None = None  # nejvíc kanálů ze všech zvukových stop
    layout: str | None = None
    audio_tracks: int = 0
    tracks: str | None = None  # popis stop (jazyky), pokud ho stránka uvádí
    score: int | None = None  # hodnocení palci (+/−), když ho Fastshare zobrazí
    comments: int | None = None
    title: str | None = None

    @property
    def resolution(self) -> str | None:
        return f"{self.width}×{self.height}" if self.width and self.height else None

    @property
    def surround(self) -> bool | None:
        if self.layout and SURROUND_LAYOUT.search(self.layout):
            return True
        if self.channels is not None:
            return self.channels > 2
        if self.layout:
            return False if re.search(r"stereo|mono", self.layout, re.I) else None
        return None

    @property
    def audio(self) -> str | None:
        """Krátký popis zvuku: „stereo“, „5.1“, „7.1“…"""
        if self.layout and (m := SURROUND_LAYOUT.search(self.layout)):
            return m.group(0)
        if self.channels is not None:
            return _CHANNEL_NAMES.get(self.channels, f"{self.channels} kanálů")
        if self.layout:
            return self.layout.split("(", 1)[0].strip()[:20] or None
        return None

    def to_dict(self) -> dict[str, object]:
        data = asdict(self)
        data.update(resolution=self.resolution, surround=self.surround, audio=self.audio)
        return data


def parse_details(page: str) -> FileDetails:
    """Vyčte podrobnosti ze stránky souboru (struktura webu Fastshare.cloud)."""
    d = FileDetails()
    if m := RESDUR.search(page):
        block = _text(m.group(1))
        if res := RESOLUTION.search(block):
            w, h = int(res.group(1)), int(res.group(2))
            if min(w, h) >= 100 and max(w, h) <= 8000:
                d.width, d.height = w, h
        if dur := DURATION.search(block):
            d.duration = dur.group(1)
    for col in TECH_COL.findall(page):
        head = _text(col.split("<br", 1)[0]).lower()
        codec = CODEC.search(col)
        if head.startswith("video"):
            d.video_codec = _text(codec.group(1))[:60] if codec else None
        elif head.startswith("audio"):
            d.audio_tracks += 1
            ch = CHANNELS.search(col)
            channels = int(ch.group(1)) if ch else None
            layout = LAYOUT.search(col)
            if d.audio_tracks == 1 or (channels or 0) > (d.channels or 0):
                d.channels = channels
                d.layout = _text(layout.group(1))[:40] if layout else None
                d.audio_codec = _text(codec.group(1))[:60] if codec else None
    if m := TRACKS.search(page):
        d.tracks = _text(m.group(1))[:200] or None
    if m := SCORE.search(page):
        d.score = int(m.group(1))
    if m := COMMENTS_LIST.search(page):
        d.comments = len(COMMENT.findall(m.group(1)))
    if m := TITLE.search(page):
        d.title = html.unescape(m.group(1))
    return d


class DetailsCache:
    """Mezipaměť podrobností podle čísla souboru (klíč z normalize_url)."""

    def __init__(self, ttl: float = CACHE_TTL, max_items: int = CACHE_MAX) -> None:
        self._ttl = ttl
        self._max = max_items
        self._data: dict[str, tuple[float, FileDetails]] = {}

    def get(self, key: str) -> FileDetails | None:
        hit = self._data.get(key)
        if hit is None:
            return None
        if time.monotonic() - hit[0] > self._ttl:
            del self._data[key]
            return None
        return hit[1]

    def put(self, key: str, value: FileDetails) -> None:
        if len(self._data) >= self._max:  # nejstarší pryč
            for old in sorted(self._data, key=lambda k: self._data[k][0])[: self._max // 10 or 1]:
                del self._data[old]
        self._data[key] = (time.monotonic(), value)

    def lookup(self, urls: Iterable[str]) -> dict[str, FileDetails]:
        found = {}
        for url in urls:
            key = normalize_url(url)
            if (d := self.get(key)) is not None:
                found[key] = d
        return found


@dataclass
class FetchReport:
    loaded: int = 0
    cached: int = 0
    failed: int = 0
    skipped: int = 0  # přes limit MAX_PAGES


async def fetch_details(
    urls: Iterable[str],
    plugin: FastsharePlugin,
    client_factory: Callable[[], httpx2.AsyncClient],
    cache: DetailsCache,
    *,
    limit: int = MAX_PAGES,
    concurrency: int = CONCURRENCY,
) -> FetchReport:
    """Načte do mezipaměti podrobnosti souborů, které v ní ještě nejsou."""
    report = FetchReport()
    todo: dict[str, str] = {}
    seen: set[str] = set()
    for url in urls:
        key = normalize_url(url)
        if key in seen:
            continue
        seen.add(key)
        if cache.get(key) is not None:
            report.cached += 1
        elif len(todo) >= limit:
            report.skipped += 1
        else:
            todo[key] = url
    if not todo:
        return report
    sem = asyncio.Semaphore(concurrency)

    async def one(client: httpx2.AsyncClient, key: str, url: str) -> None:
        async with sem:
            try:
                page = await asyncio.wait_for(plugin.public_page(url, client), PAGE_TIMEOUT)
            except (DownloadError, httpx2.HTTPError, TimeoutError):
                report.failed += 1
                return
        cache.put(key, parse_details(page))
        report.loaded += 1

    async with client_factory() as client:
        await asyncio.gather(*(one(client, k, u) for k, u in todo.items()))
    return report


def apply_details(items: list[Item], details: dict[str, FileDetails]) -> int:
    """Doplní k položkám údaje ze stránek souborů. Stránka má přednost před odhadem
    z názvu (je to skutečný údaj o souboru). Vrací počet doplněných položek."""
    applied = 0
    for item in items:
        p = item.parsed
        p.page_url = canonical_url(p.url)
        d = details.get(normalize_url(p.url))
        if d is None:
            continue
        p.details = d.to_dict()
        if d.width and d.height:
            p.resolution = d.resolution
            p.quality = quality_from_resolution(d.width, d.height)
        if (surround := d.surround) is not None:
            p.surround = surround
            p.audio = d.audio
        applied += 1
    return applied
