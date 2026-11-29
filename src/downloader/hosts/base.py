"""Rozhraní pluginu hostingu a chyby, kterými plugin řídí opakování."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field

import httpx2


class DownloadError(Exception):
    """Chyba se srozumitelnou českou zprávou pro uživatele."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class PermanentError(DownloadError):
    """Opakování nepomůže (soubor neexistuje, přístup odepřen, …)."""


class TemporaryError(DownloadError):
    """Dočasný problém – správce to zkusí znovu s rostoucí pauzou."""


@dataclass(frozen=True)
class ResolvedFile:
    """Výsledek převodu odkazu na skutečně stahovatelný soubor."""

    url: str
    filename: str | None = None
    headers: Mapping[str, str] = field(default_factory=dict)


class HostPlugin(ABC):
    #: interní jméno ukládané do databáze
    name: str
    #: popisek pro uživatele
    label: str

    @abstractmethod
    def matches(self, url: str) -> bool:
        """Umí plugin tento odkaz zpracovat?"""

    @abstractmethod
    async def resolve(self, url: str, client: httpx2.AsyncClient) -> ResolvedFile:
        """Převede odkaz na přímý odkaz (u hostingů přihlášení, čtení stránky, …)."""
