"""Rozbor a seskupení odkazů pravidly (bez AI).

Z textu odkazu a názvu souboru v adrese zjistí titul, sérii, díl, kvalitu, jazyk a velikost,
seskupí díly seriálů a verze filmů a navrhne předvýběr podle preferencí kvality.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from urllib.parse import unquote, urlsplit

QUALITY_PATTERNS: list[tuple[re.Pattern[str], int]] = [
    (re.compile(r"(?<![a-z0-9])(2160p|4k|uhd)(?![a-z0-9])", re.I), 2160),
    (re.compile(r"(?<![a-z0-9])1440p(?![a-z0-9])", re.I), 1440),
    (re.compile(r"(?<![a-z0-9])(1080[pi]|full ?hd|fhd)(?![a-z0-9])", re.I), 1080),
    (re.compile(r"(?<![a-z0-9])(720p|hd ?ready)(?![a-z0-9])", re.I), 720),
    (re.compile(r"(?<![a-z0-9])576p(?![a-z0-9])", re.I), 576),
    (re.compile(r"(?<![a-z0-9])(480p|dvdrip|dvd|sd|xvid)(?![a-z0-9])", re.I), 480),
]
SEASON_EPISODE = [
    re.compile(r"(?<![a-z0-9])s(\d{1,2})[ ._-]?e(\d{1,3})(?![0-9])", re.I),
    re.compile(r"(?<![a-z0-9])(\d{1,2})x(\d{2,3})(?![0-9])", re.I),
]
SEASON_ONLY = [
    re.compile(r"(?<![a-z0-9])(\d{1,2})\.?\s*s[eé]rie(?![a-z])", re.I),
    re.compile(r"s[eé]rie\s*(\d{1,2})(?![0-9])", re.I),
    re.compile(r"(?<![a-z0-9])season\s*(\d{1,2})(?![0-9])", re.I),
]
EPISODE_ONLY = [
    re.compile(r"(?<![a-z])d[ií]l\s*(\d{1,3})(?![0-9])", re.I),
    re.compile(r"(?<![a-z0-9])(\d{1,3})\.\s*d[ií]l(?![a-z])", re.I),
    re.compile(r"(?<![a-z])ep(?:izoda|isode)?\.?\s*(\d{1,3})(?![0-9])", re.I),
    re.compile(r"(?<![a-z])part\s*(\d{1,3})(?![0-9])", re.I),
    re.compile(r"\s[-–]\s(\d{1,3})\s[-–]\s"),  # „Název - 04 - Podtitul“
]
LANG_PATTERNS = {
    "dabing": re.compile(r"(?<![a-z])(cz\s*dab\w*|dab(ing)?|dabovan\w*)(?![a-z])", re.I),
    "titulky": re.compile(r"(?<![a-z])(cz\s*tit\w*|tit(ulky)?|subs?|subtitles)(?![a-z])", re.I),
    "cz": re.compile(r"(?<![a-z])(cz|cze|czech|cesky|česky)(?![a-z])", re.I),
    "sk": re.compile(r"(?<![a-z])(sk|slovak)(?![a-z])", re.I),
    "en": re.compile(r"(?<![a-z])(en|eng|english)(?![a-z])", re.I),
}
#: rozlišení z náhledu / popisu, např. „1440x1080“, „720 × 544“
RESOLUTION = re.compile(r"(?<![0-9])(\d{3,4})\s*[x×]\s*(\d{3,4})(?![0-9])", re.I)
#: prostorový zvuk (5.1, 7.1, DTS, AC3, DD+, Atmos…) a stereo
AUDIO_PATTERNS: list[tuple[re.Pattern[str], str, bool]] = [
    (re.compile(r"(?<![a-z0-9])(atmos)(?![a-z])", re.I), "Atmos", True),
    (re.compile(r"(?<![0-9.])7[.,_-]1(?![0-9])|(?<![a-z0-9])8ch(?![a-z])", re.I), "7.1", True),
    (re.compile(r"(?<![a-z0-9])(dts(-?hd)?(-?ma)?|truehd)(?![a-z])", re.I), "DTS", True),
    (re.compile(r"(?<![0-9.])5[.,_-]1(?![0-9])|(?<![a-z0-9])6ch(?![a-z])", re.I), "5.1", True),
    (
        re.compile(r"(?<![a-z0-9])(e?-?ac-?3|ddp?\+?|dolby ?digital)(?![a-z])", re.I),
        "Dolby Digital",
        True,
    ),
    (re.compile(r"(?<![a-z])(surround|prostorov\w*)(?![a-z])", re.I), "prostorový", True),
    (re.compile(r"(?<![0-9.])2[.,_-]0(?![0-9])|(?<![a-z])stereo(?![a-z])", re.I), "stereo", False),
]
YEAR = re.compile(r"(?<![0-9])(19[3-9]\d|20[0-4]\d)(?![0-9])")
SIZE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(TB|GB|MB|GiB|MiB)\b", re.I)
VIDEO_EXT = re.compile(r"\.(mkv|mp4|avi|mov|wmv|m4v|ts|iso|zip|rar|7z)$", re.I)
_SEPARATORS = re.compile(r"[._\-\[\]()]+")
_SPACES = re.compile(r"\s+")

#: odkud se odřízne titul – první výskyt čehokoli z těchto značek
_TITLE_STOPS: list[re.Pattern[str]] = [
    *SEASON_EPISODE,
    *SEASON_ONLY,
    *EPISODE_ONLY,
    YEAR,
    RESOLUTION,
    *(p for p, _ in QUALITY_PATTERNS),
    *(p for p, _, _ in AUDIO_PATTERNS),
    *LANG_PATTERNS.values(),
]


def quality_from_resolution(width: int, height: int) -> int:
    """Úroveň kvality z rozlišení (bere i šířku – 1440x1080 i 1920x800 jsou 1080p)."""
    if width < height:  # na výšku
        width, height = height, width
    if height >= 2000 or width >= 3800:
        return 2160
    if height >= 1400 or width >= 2500:
        return 1440
    if height >= 1000 or width >= 1900:
        return 1080
    if height >= 700 or width >= 1260:
        return 720
    if height >= 540:
        return 576
    return 480


@dataclass
class Preferences:
    quality_min: int = 1080
    quality_prefer: int = 2160
    prefer_surround: bool = True


@dataclass
class ParsedLink:
    id: str
    url: str
    label: str
    title: str
    title_key: str
    season: int | None = None
    episode: int | None = None
    quality: int | None = None
    year: int | None = None
    lang: list[str] = field(default_factory=list)
    size_text: str | None = None
    resolution: str | None = None  # např. „1440×1080“ z náhledu
    audio: str | None = None  # např. „5.1“, „DTS“, „stereo“
    surround: bool = False
    page_url: str | None = None  # stránka souboru (odkaz ↗ v okně výběru)
    details: dict[str, object] | None = None  # údaje ze stránky souboru (links.details)


@dataclass
class Item:
    parsed: ParsedLink
    duplicate_of: str | None = None
    already: str | None = None  # "downloaded" | "queued"
    preselect: bool = False
    reason: str = ""

    def to_dict(self) -> dict[str, object]:
        p = self.parsed
        return {
            "id": p.id,
            "url": p.url,
            "label": p.label,
            "episode": p.episode,
            "season": p.season,
            "quality": p.quality,
            "year": p.year,
            "lang": p.lang,
            "size_text": p.size_text,
            "resolution": p.resolution,
            "audio": p.audio,
            "surround": p.surround,
            "page_url": p.page_url or p.url,
            "details": p.details,
            "duplicate_of": self.duplicate_of,
            "already": self.already,
            "preselect": self.preselect,
            "reason": self.reason,
        }


@dataclass
class Group:
    key: str
    title: str
    kind: str  # serie | film
    season: int | None
    items: list[Item]

    def to_dict(self) -> dict[str, object]:
        return {
            "key": self.key,
            "title": self.title,
            "kind": self.kind,
            "season": self.season,
            "items": [i.to_dict() for i in self.items],
        }


# --- rozbor jednoho odkazu ----------------------------------------------------------


def strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def filename_from_fastshare(url: str) -> str:
    path = urlsplit(url).path.rstrip("/")
    last = unquote(path.rsplit("/", 1)[-1]) if path else ""
    return "" if last.isdigit() else last


def normalize_url(url: str) -> str:
    """Klíč pro duplicity: bez fragmentu, www a koncového lomítka; u Fastshare jen číslo souboru."""
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").removeprefix("www.")
    path = parts.path.rstrip("/")
    m = re.match(r"^/(\d+)(/|$)", path)
    if host.startswith("fastshare.") and m:
        return f"fastshare:{m.group(1)}"
    return f"{host}{path}?{parts.query}" if parts.query else f"{host}{path}"


def _first(patterns: Iterable[re.Pattern[str]], text: str) -> re.Match[str] | None:
    found = [m for p in patterns if (m := p.search(text))]
    return min(found, key=lambda m: m.start()) if found else None


def clean_title(raw: str) -> str:
    text = VIDEO_EXT.sub("", raw)
    stop = _first(_TITLE_STOPS, text)
    if stop is not None and stop.start() > 0:
        text = text[: stop.start()]
    text = _SEPARATORS.sub(" ", text)
    text = _SPACES.sub(" ", text).strip(" -–:,")
    if text and text == text.lower():
        text = text[:1].upper() + text[1:]
    return text


#: šum v textu karty, který nepatří do názvu (délka, rozlišení, velikost, štítek HD)
_NOISE = [
    re.compile(r"(?<![0-9])\d{1,2}:\d{2}(?::\d{2})?(?![0-9])"),
    RESOLUTION,
    SIZE,
    re.compile(r"(?<![a-z])(hd|sd|uhd|4k)(?![a-z])\s*(?=\S)", re.I),
]


def strip_noise(text: str) -> str:
    for pattern in _NOISE:
        text = pattern.sub(" ", text)
    return _SPACES.sub(" ", text).strip(" -–|·,")


def parse_link(
    link_id: str, url: str, text: str | None = None, context: str | None = None
) -> ParsedLink:
    """`text` = text odkazu, `context` = text karty kolem odkazu (rozlišení, velikost…)."""
    fname = filename_from_fastshare(url)
    raw_text = (text or "").strip()
    card = (context or "").strip()
    label_text = strip_noise(raw_text)
    # díl, rok a název jen z textu odkazu a názvu souboru; kvalita a zvuk i z karty
    source = f"{label_text} {fname}".strip() if label_text != fname else label_text
    work = _SEPARATORS.sub(" ", source)
    everything = f"{raw_text} {card} {fname}"
    label = label_text if len(label_text) >= 4 and label_text != url else (fname or url)

    season = episode = None
    if m := _first(SEASON_EPISODE, work):
        season, episode = int(m.group(1)), int(m.group(2))
    else:
        if m := _first(SEASON_ONLY, work):
            season = int(m.group(1))
        if m := _first(EPISODE_ONLY, work) or _first(EPISODE_ONLY, label_text):
            episode = int(m.group(1))

    # kvalita: skutečné rozlišení z karty má přednost před značkou v názvu
    resolution = None
    quality = None
    if res := RESOLUTION.search(everything):
        w, h = int(res.group(1)), int(res.group(2))
        if min(w, h) >= 200 and max(w, h) <= 8000:
            resolution = f"{w}×{h}"
            quality = quality_from_resolution(w, h)
    if quality is None:
        for pattern, value in QUALITY_PATTERNS:
            if pattern.search(_SEPARATORS.sub(" ", everything)):
                quality = value
                break

    audio, surround = None, False
    for pattern, name, is_surround in AUDIO_PATTERNS:
        if pattern.search(f"{raw_text} {card} {fname}"):
            audio, surround = name, is_surround
            break

    lang = [name for name, p in LANG_PATTERNS.items() if p.search(work)]
    if ("dabing" in lang or "titulky" in lang) and "cz" not in lang and "sk" not in lang:
        lang.append("cz")
    year_m = YEAR.search(work)
    size_m = SIZE.search(raw_text) or SIZE.search(card)

    title = clean_title(label_text if clean_title(label_text) else fname) or clean_title(fname)
    if not title:
        title = label
    key = _SPACES.sub(" ", strip_accents(title).lower()).strip()
    return ParsedLink(
        id=link_id,
        url=url,
        label=label,
        title=title,
        title_key=key,
        season=season,
        episode=episode,
        quality=quality,
        year=int(year_m.group(1)) if year_m else None,
        lang=lang,
        size_text=f"{size_m.group(1)} {size_m.group(2).upper()}" if size_m else None,
        resolution=resolution,
        audio=audio,
        surround=surround,
    )


# --- výběr nejlepší verze -------------------------------------------------------------


def _score(p: ParsedLink, prefs: Preferences) -> tuple[int, int, int, int, int]:
    """Vyšší je lepší: preferovaná kvalita, splnění minima, prostorový zvuk, výše kvality,
    čeština. Prostorový zvuk tedy vyhraje nad vyšším rozlišením jen v rámci stejné úrovně
    (obě verze splní minimum a žádná nemá preferovanou kvalitu)."""
    q = p.quality or 0
    return (
        int(q == prefs.quality_prefer),
        int(q >= prefs.quality_min),
        int(p.surround and prefs.prefer_surround),
        q,
        int("cz" in p.lang),
    )


def _choose(versions: list[Item], prefs: Preferences) -> None:
    """Z verzí jednoho dílu / filmu předvybere nejvýš jednu."""
    candidates = [i for i in versions if i.duplicate_of is None and i.already is None]
    for i in versions:
        if i.duplicate_of is not None:
            i.reason = "duplicita"
        elif i.already == "downloaded":
            i.reason = "už staženo"
        elif i.already == "queued":
            i.reason = "už ve frontě"
    if not candidates:
        return
    best = max(candidates, key=lambda i: _score(i.parsed, prefs))
    for i in candidates:
        q = i.parsed.quality
        if i is best:
            if q is not None and q < prefs.quality_min:
                i.reason = f"pod {prefs.quality_min}p"
            elif q is None and len(candidates) > 1:
                i.reason = "kvalita neznámá"
            else:
                i.preselect = True
                i.reason = "nejlepší verze" if len(candidates) > 1 else ""
        elif q is not None and q < prefs.quality_min:
            i.reason = f"pod {prefs.quality_min}p"
        else:
            i.reason = "jiná verze"


# --- seskupení --------------------------------------------------------------------------


def prepare_items(
    links: Sequence[tuple[str, str | None] | tuple[str, str | None, str | None]],
    already: dict[str, str] | None = None,
) -> list[Item]:
    """Rozbor všech odkazů, označení duplicit a „už staženo“. Id = pořadí odkazu."""
    already = already or {}
    items: list[Item] = []
    seen: dict[str, str] = {}
    for idx, link in enumerate(links):
        url, text = link[0], link[1]
        context = link[2] if len(link) > 2 else None
        p = parse_link(str(idx), url, text, context)
        item = Item(p)
        norm = normalize_url(url)
        if norm in seen:
            item.duplicate_of = seen[norm]
        else:
            seen[norm] = p.id
        item.already = already.get(norm)
        items.append(item)
    sync_duplicates(items)
    return items


def sync_duplicates(items: list[Item]) -> None:
    """Duplicita patří do skupiny (a ke dílu) svého originálu."""
    for item in items:
        if item.duplicate_of is not None:
            orig = items[int(item.duplicate_of)].parsed
            p = item.parsed
            p.title, p.title_key = orig.title, orig.title_key
            p.season, p.episode, p.year = orig.season, orig.episode, orig.year


def group_items(items: list[Item], prefs: Preferences | None = None) -> list[Group]:
    prefs = prefs or Preferences()
    for item in items:
        item.preselect, item.reason = False, ""
    series: dict[tuple[str, int], list[Item]] = {}
    films: dict[str, list[Item]] = {}
    for item in items:
        p = item.parsed
        if p.episode is not None:
            series.setdefault((p.title_key, p.season or 1), []).append(item)
        else:
            films.setdefault(p.title_key, []).append(item)

    groups: list[Group] = []
    for (key, season), members in sorted(series.items()):
        by_episode: dict[int, list[Item]] = {}
        for i in members:
            by_episode.setdefault(i.parsed.episode or 0, []).append(i)
        for versions in by_episode.values():
            _choose(versions, prefs)
        members.sort(key=lambda i: (i.parsed.episode or 0, -(i.parsed.quality or 0)))
        title = members[0].parsed.title
        groups.append(
            Group(f"{key}|s{season}", f"{title} – série {season}", "serie", season, members)
        )
    for key, members in sorted(films.items()):
        _choose(members, prefs)
        members.sort(key=lambda i: -(i.parsed.quality or 0))
        p = members[0].parsed
        title = f"{p.title} ({p.year})" if p.year else p.title
        groups.append(Group(key, title, "film", None, members))
    return groups


def analyze(
    links: Sequence[tuple[str, str | None] | tuple[str, str | None, str | None]],
    prefs: Preferences | None = None,
    already: dict[str, str] | None = None,
) -> list[Group]:
    """`links` = [(url, text)], `already` = {normalizovaná url: "downloaded"|"queued"}."""
    return group_items(prepare_items(links, already), prefs)
