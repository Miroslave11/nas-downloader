"""Pluginy hostingů. Nový hosting = nový modul + záznam v `default_registry()`."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from downloader.hosts.base import HostPlugin
from downloader.hosts.direct import DirectPlugin
from downloader.hosts.fastshare import Credentials, FastsharePlugin


class HostRegistry:
    """Vybírá plugin podle odkazu. Pořadí je důležité – obecný `direct` je poslední."""

    def __init__(self, plugins: Sequence[HostPlugin]) -> None:
        self._plugins = list(plugins)

    def for_url(self, url: str) -> HostPlugin | None:
        return next((p for p in self._plugins if p.matches(url)), None)

    def by_name(self, name: str) -> HostPlugin | None:
        return next((p for p in self._plugins if p.name == name), None)


def default_registry(
    fastshare_credentials: Callable[[], Credentials | None] | None = None,
) -> HostRegistry:
    fastshare = FastsharePlugin(fastshare_credentials or (lambda: None))
    return HostRegistry([fastshare, DirectPlugin()])
