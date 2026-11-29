"""Plugin Fastshare proti vymyšlené napodobenině webu (žádné skutečné účty ani stránky)."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import httpx2
import pytest
from fastapi.testclient import TestClient

from downloader.app import create_app
from downloader.config import Settings
from downloader.db import Database
from downloader.hosts import default_registry
from downloader.hosts.base import PermanentError, ResolvedFile
from downloader.hosts.fastshare import FastsharePlugin, canonical_url, parse_account
from downloader.manager import DownloadManager
from downloader.models import Status
from tests.fake_server import PAYLOAD, FakeServer
from tests.helpers import setup_auth
from tests.test_manager import run_to_end

LOGIN = "uzivatel@example.com"
PASSWORD = "vymyslene-heslo"  # noqa: S105
FILE_URL = "https://fastshare.cz/1234567/ukazka-dovolena.zip"
LOGOUT = '<a href="/logout.php">Odhlásit</a>'


@dataclass
class FakeFastshare:
    """Napodobenina chování webu: přihlášení, profil, stránka souboru, stahovací server."""

    credit: str = "<td>152.30 GB</td>"
    file_state: str = "ok"  # ok | deleted | no_credit | direct
    sessions: set[str] = field(default_factory=set)
    logins: int = 0

    def _logged(self, request: httpx2.Request) -> bool:
        cookie = request.headers.get("cookie", "")
        return any(f"PHPSESSID={s}" in cookie for s in self.sessions)

    async def handler(self, request: httpx2.Request) -> httpx2.Response:
        url = request.url
        if url.host == "fastshare.cloud" and url.path == "/sql.php":
            form = dict(x.split("=", 1) for x in request.content.decode().split("&"))
            if form.get("login") == "uzivatel%40example.com" and form.get("heslo") == PASSWORD:
                self.logins += 1
                sid = f"s{self.logins}"
                self.sessions.add(sid)
                return httpx2.Response(
                    200,
                    html=f"<html>{LOGOUT}<p>Profil</p>{self.credit}</html>",
                    headers={"set-cookie": f"PHPSESSID={sid}; Path=/; Domain=fastshare.cloud"},
                )
            return httpx2.Response(200, html="<html><form>Přihlášení</form></html>")
        if url.host == "fastshare.cloud" and url.path == "/user":
            if self._logged(request):
                return httpx2.Response(
                    200, html=f"<html>{LOGOUT}<table>{self.credit}</table></html>"
                )
            return httpx2.Response(200, html='<html><a href="/login">Přihlásit</a></html>')
        if url.host in ("fastshare.cz", "www.fastshare.cz") and url.path != "/user":
            # starý web jen přesměruje na .cloud (session z .cz tam neplatí)
            target = f"https://fastshare.cloud{url.path}"
            return httpx2.Response(
                200, html=f'<meta http-equiv="refresh" content="0; URL={target}">'
            )
        if url.host == "fastshare.cloud" and url.path.startswith("/1234567/"):
            if not self._logged(request):
                return httpx2.Response(200, html="<html><b>Download for FREE</b></html>")
            if self.file_state == "deleted":
                return httpx2.Response(
                    200, html=f"<html>{LOGOUT}<h1>The file has been deleted</h1>"
                )
            if self.file_state == "no_credit":
                return httpx2.Response(
                    200, html=f"<html>{LOGOUT}<p>You do not have enough credit for this file</p>"
                )
            if self.file_state == "direct":
                return httpx2.Response(
                    302,
                    headers={"location": "https://data7.fastshare.cloud/download.php?id=1234567"},
                )
            return httpx2.Response(
                200,
                html=(
                    f"<html>{LOGOUT}"
                    '<h1 title="Ukázka dovolená.zip" class="section_title video_title">Ukázka</h1>'
                    '<a href="https://data7.fastshare.cloud/download.php?id=1234567&amp;h=abc">'
                    "Stáhnout</a></html>"
                ),
            )
        if url.host == "data7.fastshare.cloud" and url.path == "/download.php":
            if not self._logged(request):
                return httpx2.Response(403)
            # skutečný stream jako ze sítě (Range, content-length)
            return await FakeServer(filename=None).handler(request)
        return httpx2.Response(404)

    def client(self) -> httpx2.AsyncClient:
        return httpx2.AsyncClient(transport=httpx2.MockTransport(self.handler))


def plugin_with(creds: tuple[str, str] | None = (LOGIN, PASSWORD)) -> FastsharePlugin:
    return FastsharePlugin(lambda: creds)


@pytest.mark.parametrize(
    ("url", "ok"),
    [
        (FILE_URL, True),
        ("https://www.fastshare.cz/1234567/a.zip#x", True),
        ("https://fastshare.com/1234567/a.zip", True),
        ("https://fastshare.cloud/0a1b2c3d4e", True),
        ("https://fastshare.cz/user", False),
        ("https://example.com/1234567/a.zip", False),
    ],
)
def test_matches(url: str, ok: bool) -> None:
    assert plugin_with().matches(url) is ok


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (FILE_URL, "https://fastshare.cloud/1234567/ukazka-dovolena.zip"),
        ("https://www.fastshare.cz/1/a.zip#x", "https://fastshare.cloud/1/a.zip"),
        ("http://FastShare.com/0a1b2c3d", "https://fastshare.cloud/0a1b2c3d"),
        ("https://fastshare.cloud/1/a.zip", "https://fastshare.cloud/1/a.zip"),
    ],
)
def test_canonical_url(url: str, expected: str) -> None:
    assert canonical_url(url) == expected


def test_registry_prefers_fastshare() -> None:
    reg = default_registry()
    p1 = reg.for_url(FILE_URL)
    p2 = reg.for_url("https://example.com/a.zip")
    assert p1 is not None and p1.name == "fastshare"
    assert p2 is not None and p2.name == "direct"


@pytest.mark.parametrize(
    ("page", "premium", "credit", "until", "unlimited"),
    [
        ("<td>152.30 GB</td>", True, 152_300_000_000, None, False),
        ("<td>512 MB</td>", True, 512_000_000, None, False),
        ("<td>0 MB</td>", False, 0, None, False),
        (">Active until 31.12.2026<", True, None, date(2026, 12, 31), True),
        ("Unlimited downloading", True, None, None, True),
        ("<p>nic</p>", False, None, None, False),
    ],
)
def test_parse_account(
    page: str, premium: bool, credit: int | None, until: date | None, unlimited: bool
) -> None:
    info = parse_account(page)
    assert (info.premium, info.credit_bytes, info.valid_until, info.unlimited) == (
        premium,
        credit,
        until,
        unlimited,
    )


async def test_resolve_finds_premium_link_and_name() -> None:
    site = FakeFastshare()
    plugin = plugin_with()
    async with site.client() as client:
        r = await plugin.resolve(FILE_URL, client)
    assert isinstance(r, ResolvedFile)
    assert r.url == "https://data7.fastshare.cloud/download.php?id=1234567&h=abc"
    assert r.filename == "Ukázka dovolená.zip"
    assert site.logins == 1


async def test_session_is_reused_and_renewed() -> None:
    site = FakeFastshare()
    plugin = plugin_with()
    async with site.client() as client:
        await plugin.resolve(FILE_URL, client)
    async with site.client() as client:
        await plugin.resolve(FILE_URL, client)
    assert site.logins == 1  # druhé stažení použilo uloženou session
    site.sessions.clear()  # session na serveru vypršela
    async with site.client() as client:
        await plugin.resolve(FILE_URL, client)
    assert site.logins == 2


@pytest.mark.parametrize(
    ("state", "message"),
    [("deleted", "smazán"), ("no_credit", "kreditu")],
)
async def test_file_errors(state: str, message: str) -> None:
    site = FakeFastshare(file_state=state)
    async with site.client() as client:
        with pytest.raises(PermanentError, match=message):
            await plugin_with().resolve(FILE_URL, client)


async def test_wrong_password_and_missing_account() -> None:
    site = FakeFastshare()
    async with site.client() as client:
        with pytest.raises(PermanentError, match="zkontroluj e-mail a heslo"):
            await plugin_with((LOGIN, "spatne")).resolve(FILE_URL, client)
        with pytest.raises(PermanentError, match="Nastavení"):
            await plugin_with(None).resolve(FILE_URL, client)


async def test_direct_download_redirect() -> None:
    site = FakeFastshare(file_state="direct")
    async with site.client() as client:
        r = await plugin_with().resolve(FILE_URL, client)
    assert r.url == "https://data7.fastshare.cloud/download.php?id=1234567"


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    database = Database(tmp_path / "downloader.db")
    yield database
    database.close()


async def test_full_download_through_manager(db: Database, tmp_path: Path) -> None:
    site = FakeFastshare()
    target = tmp_path / "data"
    target.mkdir()
    mgr = DownloadManager(
        db,
        default_registry(lambda: (LOGIN, PASSWORD)),
        client_factory=site.client,
        retry_delays=(0,),
        tick=0.02,
    )
    item = mgr.add([FILE_URL], "Petr", target).added[0]
    assert item.host == "fastshare"
    d = await run_to_end(db, mgr, item)
    assert d.status == Status.COMPLETED, d.error
    assert d.filename == "Ukázka dovolená.zip"
    assert (target / "Ukázka dovolená.zip").read_bytes() == PAYLOAD


def test_api_account(tmp_path: Path) -> None:
    site = FakeFastshare(credit="<td>42.5 GB</td>")
    (tmp_path / "data").mkdir()
    settings = Settings(
        env="dev",
        host="127.0.0.1",
        port=8080,
        config_dir=tmp_path / "config",
        data_dir=tmp_path / "data",
    )
    with TestClient(create_app(settings, client_factory=site.client)) as client:
        setup_auth(client)
        assert client.get("/api/fastshare").json()["configured"] is False
        assert client.post("/api/fastshare/check").status_code == 409
        assert client.put("/api/fastshare", json={"login": LOGIN}).status_code == 422

        r = client.put("/api/fastshare", json={"login": LOGIN, "password": PASSWORD})
        body = r.json()
        assert body == {"configured": True, "login": LOGIN, "has_password": True}
        assert PASSWORD not in r.text

        r = client.post("/api/fastshare/check")
        assert r.status_code == 200
        assert r.json()["credit_bytes"] == 42_500_000_000 and r.json()["premium"] is True

        # změna jen e-mailu ponechá heslo
        r = client.put("/api/fastshare", json={"login": "jiny@example.com"})
        assert r.json()["has_password"] is True
        r = client.post("/api/fastshare/check")
        assert r.status_code == 502 and "heslo" in r.json()["detail"]

        assert client.delete("/api/fastshare").json()["configured"] is False
    secrets = (tmp_path / "config" / "secrets.json").read_text(encoding="utf-8")
    assert PASSWORD not in secrets
