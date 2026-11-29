"""Plugin pro obyčejné přímé odkazy na soubor."""

from __future__ import annotations

import httpx2

from downloader.files import is_valid_http_url
from downloader.hosts.base import HostPlugin, ResolvedFile


class DirectPlugin(HostPlugin):
    name = "direct"
    label = "Přímý odkaz"

    def matches(self, url: str) -> bool:
        return is_valid_http_url(url)

    async def resolve(self, url: str, client: httpx2.AsyncClient) -> ResolvedFile:
        return ResolvedFile(url=url)
