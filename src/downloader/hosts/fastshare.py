"""Plugin pro Fastshare (premium účet).

Fastshare nemá veřejné API – plugin se chová jako prohlížeč:
  1. přihlášení formulářem (e-mail + heslo), session cookie si pamatuje v paměti,
  2. stav účtu čte ze stránky profilu,
  3. na stránce souboru najde přímý odkaz `…/download.php?id=…` pro premium stažení.

Postup vychází z veřejně dostupného popisu chování webu (viz docs/technicka-dokumentace),
kód je napsaný nezávisle. Když Fastshare změní web, upraví se jen tento soubor.
"""

from __future__ import annotations

import asyncio
import html
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

import httpx2

from downloader.hosts.base import HostPlugin, PermanentError, ResolvedFile, TemporaryError

# Web se přestěhoval na fastshare.cloud – staré adresy .cz/.com jen přesměrují (cookies
# přihlášení z .cz by se na .cloud neposlaly), proto se vše převádí na .cloud.
DOMAIN = "fastshare.cloud"
BASE = f"https://{DOMAIN}"
LOGIN_URL = f"{BASE}/sql.php"
PROFILE_URL = f"{BASE}/user"

HOST_RE = re.compile(r"^https?://(?:www\.)?fastshare\.(?:cz|com|cloud)(?=/)", re.IGNORECASE)
URL_PATTERN = re.compile(
    r"^https?://(?:www\.)?fastshare\.(?:cz|com|cloud)/(?:\d+/[^\s]+|[0-9a-f]{6,}\b)",
    re.IGNORECASE,
)
LOGGED_IN_MARKER = 'href="/logout.php"'
PREMIUM_LINK = re.compile(
    r"""(https?://[\w.-]+\.fastshare\.(?:cz|com|cloud)/download\.php\?id=\d+[^"'<>\s]*)""",
    re.IGNORECASE,
)
OFFLINE = re.compile(
    r">\s*(The file has been deleted|Requested page not found|This file is no longer available"
    r"|Soubor byl smazán|Požadovaná stránka nebyla nalezena|Tento soubor již není k dispozici)",
    re.IGNORECASE,
)
NO_CREDIT = re.compile(r" credit for |nedostatek kreditu|nemáte dostatek kreditu", re.IGNORECASE)
MAINTENANCE = re.compile(r"\b(maintenance|maintainance|temporarily|údržba)\b", re.IGNORECASE)
NAME = re.compile(r'<h[12] title="([^"]+)" class="section_title', re.IGNORECASE)
ACTIVE_UNTIL = re.compile(r">\s*(?:Active until|Aktivní do)\s*(\d{1,2})\.(\d{1,2})\.(\d{4})\s*<")
TRAFFIC = re.compile(r"<td>\s*([\d.,]+)\s*([KMGT])B\s*</td>", re.IGNORECASE)
UNLIMITED = re.compile(r"Unlimited downloading|Neomezené stahování", re.IGNORECASE)

_UNITS = {"K": 10**3, "M": 10**6, "G": 10**9, "T": 10**12}

Credentials = tuple[str, str]


@dataclass(frozen=True)
class AccountInfo:
    premium: bool
    credit_bytes: int | None
    valid_until: date | None
    unlimited: bool


def canonical_url(url: str) -> str:
    """Adresu souboru na fastshare.cz/.com převede na fastshare.cloud (bez kotvy)."""
    return HOST_RE.sub(BASE, url.split("#", 1)[0].strip(), count=1)


def parse_account(page: str) -> AccountInfo:
    """Vyčte stav účtu ze stránky profilu."""
    if UNLIMITED.search(page):
        return AccountInfo(premium=True, credit_bytes=None, valid_until=None, unlimited=True)
    m = ACTIVE_UNTIL.search(page)
    if m:
        d, mo, y = (int(x) for x in m.groups())
        return AccountInfo(
            premium=True, credit_bytes=None, valid_until=date(y, mo, d), unlimited=True
        )
    t = TRAFFIC.search(page)
    if t:
        amount = float(t.group(1).replace(",", "."))
        credit = int(amount * _UNITS[t.group(2).upper()])
        return AccountInfo(
            premium=credit > 0, credit_bytes=credit, valid_until=None, unlimited=False
        )
    return AccountInfo(premium=False, credit_bytes=None, valid_until=None, unlimited=False)


class FastsharePlugin(HostPlugin):
    name = "fastshare"
    label = "Fastshare"

    def __init__(self, credentials: Callable[[], Credentials | None]) -> None:
        self._credentials = credentials
        self._cookies = httpx2.Cookies()
        self._login_lock = asyncio.Lock()
        self._logged_in_as: str | None = None

    def matches(self, url: str) -> bool:
        return bool(URL_PATTERN.match(url.split("#", 1)[0]))

    def forget_session(self) -> None:
        """Po změně účtu v Nastavení zahodí staré přihlášení."""
        self._cookies = httpx2.Cookies()
        self._logged_in_as = None

    # --- přihlášení -------------------------------------------------------------

    def _creds(self) -> Credentials:
        creds = self._credentials()
        if not creds:
            raise PermanentError("Pro Fastshare zadej svůj účet v Nastavení → Fastshare")
        return creds

    def _use_session(self, client: httpx2.AsyncClient) -> None:
        client.cookies.update(self._cookies)
        client.cookies.set("lang", "en", domain=DOMAIN)

    async def _get(self, client: httpx2.AsyncClient, url: str) -> httpx2.Response:
        resp = await client.get(url, follow_redirects=True)
        if resp.status_code == 503:
            raise TemporaryError("Fastshare je dočasně nedostupný (údržba)")
        if resp.status_code >= 500:
            raise TemporaryError(f"Chyba serveru Fastshare (HTTP {resp.status_code})")
        return resp

    async def login(self, client: httpx2.AsyncClient, *, force: bool = False) -> str:
        """Přihlásí se (nebo ověří platnou session). Vrací HTML stránky profilu."""
        login, password = self._creds()
        async with self._login_lock:
            self._use_session(client)
            if not force and self._logged_in_as == login:
                profile = await self._get(client, PROFILE_URL)
                if LOGGED_IN_MARKER in profile.text:
                    return profile.text
            resp = await client.post(
                LOGIN_URL, data={"login": login, "heslo": password}, follow_redirects=True
            )
            if resp.status_code >= 500:
                raise TemporaryError(f"Přihlášení k Fastshare selhalo (HTTP {resp.status_code})")
            page = resp.text
            if LOGGED_IN_MARKER not in page:
                page = (await self._get(client, PROFILE_URL)).text
            if LOGGED_IN_MARKER not in page:
                self.forget_session()
                raise PermanentError(
                    "Přihlášení k Fastshare selhalo – zkontroluj e-mail a heslo v Nastavení"
                )
            self._cookies = httpx2.Cookies(client.cookies)
            self._logged_in_as = login
            return page

    async def account(self, client: httpx2.AsyncClient) -> AccountInfo:
        return parse_account(await self.login(client, force=True))

    async def public_page(self, url: str, client: httpx2.AsyncClient) -> str:
        """HTML stránky souboru pro podrobnosti (zvuk, rozlišení, komentáře).

        Nepřihlašuje se – použije jen už existující session, jinak čte stránku jako host.
        """
        self._use_session(client)
        resp = await self._get(client, canonical_url(url))
        if resp.status_code == 404:
            raise PermanentError("Soubor na Fastshare neexistuje (HTTP 404)")
        if resp.status_code >= 400:
            raise TemporaryError(f"Fastshare vrátil HTTP {resp.status_code}")
        return resp.text

    # --- převod odkazu ----------------------------------------------------------

    async def _file_page(self, url: str, client: httpx2.AsyncClient) -> ResolvedFile | str:
        """Vrátí HTML stránky souboru, nebo rovnou ResolvedFile, když server pošle soubor."""
        async with client.stream("GET", url, follow_redirects=True) as resp:
            if resp.status_code == 404:
                raise PermanentError("Soubor na Fastshare neexistuje (HTTP 404)")
            if resp.status_code == 503:
                raise TemporaryError("Fastshare je dočasně nedostupný (údržba)")
            if resp.status_code >= 500:
                raise TemporaryError(f"Chyba serveru Fastshare (HTTP {resp.status_code})")
            ctype = resp.headers.get("content-type", "")
            if "text/html" not in ctype.lower():
                # premium „přímé stahování“: odkaz rovnou přesměroval na soubor
                return ResolvedFile(url=str(resp.url))
            await resp.aread()
            return resp.text

    async def resolve(self, url: str, client: httpx2.AsyncClient) -> ResolvedFile:
        url = canonical_url(url)
        await self.login(client)
        page = await self._file_page(url, client)
        if isinstance(page, ResolvedFile):
            return page
        if LOGGED_IN_MARKER not in page:  # session vypršela během čekání ve frontě
            await self.login(client, force=True)
            page = await self._file_page(url, client)
            if isinstance(page, ResolvedFile):
                return page

        if OFFLINE.search(page):
            raise PermanentError("Soubor byl na Fastshare smazán nebo už není dostupný")
        if NO_CREDIT.search(page):
            raise PermanentError("Nedostatek kreditu na účtu Fastshare – dobij kredit a zkus znovu")
        m = PREMIUM_LINK.search(page)
        if not m:
            if MAINTENANCE.search(page):
                raise TemporaryError("Fastshare hlásí údržbu – zkusím to později")
            raise PermanentError(
                "Na stránce Fastshare jsem nenašel odkaz ke stažení – možná se změnil web "
                "Fastshare (nahlas to prosím)"
            )
        name = NAME.search(page)
        return ResolvedFile(
            url=html.unescape(m.group(1)),
            filename=html.unescape(name.group(1)) if name else None,
            headers={"Referer": url},
        )
