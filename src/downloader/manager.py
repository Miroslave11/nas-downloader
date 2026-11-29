"""Správce stahování: fronta, souběžnost, navazování (HTTP Range) a opakování."""

from __future__ import annotations

import asyncio
import contextlib
import functools
import logging
import os
import re
import shutil
import time
from collections import deque
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import httpx2

from downloader import __version__
from downloader.db import Database, now_iso
from downloader.files import (
    filename_from_content_disposition,
    filename_from_url,
    is_valid_http_url,
    part_path,
    sanitize_filename,
    unique_path,
)
from downloader.hosts import HostRegistry
from downloader.hosts.base import PermanentError, ResolvedFile, TemporaryError
from downloader.models import ACTIVE_STATUSES, Download, Status

log = logging.getLogger("downloader.manager")

ClientFactory = Callable[[], httpx2.AsyncClient]
StopReason = Literal["pause", "cancel", "remove"]


class ActionError(Exception):
    """Akci nelze v aktuálním stavu provést (API vrátí 409)."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFoundError(ActionError):
    """Položka neexistuje (API vrátí 404)."""


_CONTENT_RANGE = re.compile(r"bytes\s+(\d+)-(\d+)/(\d+|\*)", re.IGNORECASE)
_CONTENT_RANGE_UNSATISFIED = re.compile(r"bytes\s+\*/(\d+)", re.IGNORECASE)


def default_client_factory() -> httpx2.AsyncClient:
    return httpx2.AsyncClient(
        follow_redirects=True,
        timeout=httpx2.Timeout(30.0, read=60.0),
        headers={
            "User-Agent": f"NAS-Downloader/{__version__}",
            # bez komprese – velikost na disku pak odpovídá Content-Length a Range
            "Accept-Encoding": "identity",
        },
    )


def format_bytes(n: float) -> str:
    for unit in ("B", "kB", "MB", "GB"):
        if n < 1000:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}".replace(".", ",")
        n /= 1000
    return f"{n:.1f} TB".replace(".", ",")


def _raise_for_status(code: int) -> None:
    if code in (200, 206):
        return
    if code in (404, 410):
        raise PermanentError(f"Soubor nebyl nalezen (HTTP {code})")
    if code in (401, 403):
        raise PermanentError(f"Přístup k souboru byl odepřen (HTTP {code})")
    if code == 429:
        raise TemporaryError("Server hlásí příliš mnoho požadavků (HTTP 429)")
    if code >= 500:
        raise TemporaryError(f"Chyba serveru (HTTP {code})")
    raise PermanentError(f"Server vrátil neočekávanou odpověď (HTTP {code})")


@dataclass
class _Live:
    """Průběžné údaje jednoho běžícího stahování (jen v paměti)."""

    samples: deque[tuple[float, int]] = field(default_factory=lambda: deque(maxlen=50))
    window: float = 5.0

    def add(self, t: float, done: int) -> None:
        self.samples.append((t, done))
        while len(self.samples) > 2 and t - self.samples[0][0] > self.window:
            self.samples.popleft()

    def speed(self) -> float | None:
        if len(self.samples) < 2:
            return None
        (t0, b0), (t1, b1) = self.samples[0], self.samples[-1]
        return (b1 - b0) / (t1 - t0) if t1 > t0 else None


@dataclass
class AddResult:
    added: list[Download] = field(default_factory=list)
    rejected: list[tuple[str, str]] = field(default_factory=list)


class DownloadManager:
    def __init__(
        self,
        db: Database,
        registry: HostRegistry,
        *,
        max_concurrent: int = 3,
        max_attempts: int = 5,
        retry_delays: Sequence[float] = (5, 15, 45, 120, 300),
        client_factory: ClientFactory = default_client_factory,
        chunk_size: int = 256 * 1024,
        persist_interval: float = 1.0,
        tick: float = 1.0,
        clock: Callable[[], float] = time.monotonic,
        target_check: Callable[[Path], str | None] | None = None,
    ) -> None:
        self._db = db
        self._registry = registry
        self.max_concurrent = max_concurrent
        self.max_attempts = max_attempts
        self._retry_delays = list(retry_delays) or [0]
        self._client_factory = client_factory
        self._chunk_size = chunk_size
        self._persist_interval = persist_interval
        self._tick = tick
        self._clock = clock
        self._target_check = target_check
        self._tasks: dict[int, asyncio.Task[None]] = {}
        self._live: dict[int, _Live] = {}
        self._retry_at: dict[int, float] = {}
        self._stop_reason: dict[int, StopReason] = {}
        self._wake = asyncio.Event()
        self._scheduler: asyncio.Task[None] | None = None
        self._running = False

    # --- životní cyklus ---------------------------------------------------------

    async def start(self) -> None:
        restored = self._db.reset_interrupted()
        if restored:
            log.info("Po restartu vráceno do fronty %d rozpracovaných stahování", restored)
        self._running = True
        self._scheduler = asyncio.create_task(self._schedule_loop(), name="scheduler")

    async def stop(self) -> None:
        self._running = False
        tasks = [t for t in (self._scheduler, *self._tasks.values()) if t is not None]
        for t in tasks:
            t.cancel()
        for t in tasks:
            with contextlib.suppress(asyncio.CancelledError):
                await t

    def notify(self) -> None:
        self._wake.set()

    # --- veřejné API ------------------------------------------------------------

    @property
    def active_ids(self) -> frozenset[int]:
        return frozenset(self._tasks)

    def speed(self, download_id: int) -> float | None:
        live = self._live.get(download_id)
        return live.speed() if live else None

    def add(
        self,
        urls: Iterable[str],
        user_name: str | None,
        target_dir: Path,
        target_id: int | None = None,
    ) -> AddResult:
        result = AddResult()
        seen: set[str] = set()
        for raw in urls:
            url = raw.strip()
            if not url or url in seen:
                continue
            seen.add(url)
            if not is_valid_http_url(url):
                result.rejected.append((url, "Neplatný odkaz – musí začínat http:// nebo https://"))
                continue
            plugin = self._registry.for_url(url)
            if plugin is None:
                result.rejected.append((url, "Tento odkaz zatím neumím stáhnout"))
                continue
            result.added.append(
                self._db.add(url, plugin.name, str(target_dir), user_name, target_id)
            )
        if result.added:
            self.notify()
        return result

    # --- akce uživatele ---------------------------------------------------------

    def _get(self, download_id: int) -> Download:
        d = self._db.get(download_id)
        if d is None:
            raise NotFoundError("Stahování neexistuje (možná už bylo odebráno)")
        return d

    async def pause(self, download_id: int) -> None:
        d = self._get(download_id)
        if download_id in self._tasks:
            await self._stop_task(download_id, "pause")
        elif d.status == Status.QUEUED:
            self._retry_at.pop(download_id, None)
            self._db.update(download_id, status=Status.PAUSED)
        elif d.status != Status.PAUSED:
            raise ActionError("Pozastavit lze jen čekající nebo běžící stahování")

    async def resume(self, download_id: int) -> None:
        d = self._get(download_id)
        if d.status == Status.PAUSED:
            self._db.update(download_id, status=Status.QUEUED, error=None)
            self.notify()
        elif d.status not in (Status.QUEUED, *ACTIVE_STATUSES):
            raise ActionError("Pokračovat lze jen v pozastaveném stahování")

    async def cancel(self, download_id: int) -> None:
        d = self._get(download_id)
        if download_id in self._tasks:
            await self._stop_task(download_id, "cancel")
        elif d.status in (Status.QUEUED, Status.PAUSED, *ACTIVE_STATUSES):
            self._apply_stop(d, "cancel")
        else:
            raise ActionError("Zrušit lze jen nedokončené stahování")

    async def retry(self, download_id: int) -> None:
        d = self._get(download_id)
        if d.status not in (Status.FAILED, Status.CANCELED):
            raise ActionError("Znovu lze zkusit jen stahování, které skončilo chybou či zrušením")
        self._retry_at.pop(download_id, None)
        self._db.update(download_id, status=Status.QUEUED, attempts=0, error=None, finished_at=None)
        self.notify()

    async def remove(self, download_id: int) -> None:
        """Odebere položku ze seznamu. Hotový soubor zůstává, rozpracovaný se smaže."""
        d = self._get(download_id)
        if download_id in self._tasks:
            await self._stop_task(download_id, "remove")
        else:
            self._apply_stop(d, "remove")

    async def pause_all(self) -> int:
        count = 0
        for d in self._db.all():
            if d.id in self._tasks or d.status == Status.QUEUED:
                await self.pause(d.id)
                count += 1
        return count

    async def resume_all(self) -> int:
        paused = [d for d in self._db.all() if d.status == Status.PAUSED]
        for d in paused:
            self._db.update(d.id, status=Status.QUEUED, error=None)
        if paused:
            self.notify()
        return len(paused)

    async def _stop_task(self, download_id: int, reason: StopReason) -> None:
        task = self._tasks.get(download_id)
        if task is None:
            return
        self._stop_reason[download_id] = reason
        task.cancel()
        await asyncio.wait([task])
        # úloha zrušená ještě před startem důvod nezpracovala
        if self._stop_reason.pop(download_id, None) is not None:
            d = self._db.get(download_id)
            if d is not None:
                self._apply_stop(d, reason)

    def _apply_stop(self, item: Download, reason: StopReason) -> None:
        self._retry_at.pop(item.id, None)
        part = part_path(Path(item.target_dir), item.id)
        if reason == "pause":
            self._sync_size(item)
            self._db.update(item.id, status=Status.PAUSED, error=None)
            log.info("Stahování #%d pozastaveno", item.id)
            return
        if item.status != Status.COMPLETED:
            part.unlink(missing_ok=True)
        if reason == "cancel":
            self._db.update(
                item.id, status=Status.CANCELED, size_done=0, error=None, finished_at=now_iso()
            )
            log.info("Stahování #%d zrušeno", item.id)
        else:
            self._db.delete(item.id)
            log.info("Stahování #%d odebráno ze seznamu", item.id)
        self.notify()

    # --- plánovač ---------------------------------------------------------------

    async def _schedule_loop(self) -> None:
        while self._running:
            self._fill_slots()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._wake.wait(), timeout=self._tick)
            self._wake.clear()

    def _fill_slots(self) -> None:
        free = self.max_concurrent - len(self._tasks)
        if free <= 0:
            return
        now = self._clock()
        for item in self._db.queued(exclude=self._tasks):
            if self._retry_at.get(item.id, 0.0) > now:
                continue
            task = asyncio.create_task(self._run(item), name=f"download-{item.id}")
            self._tasks[item.id] = task
            task.add_done_callback(functools.partial(self._on_done, item.id))
            free -= 1
            if free == 0:
                break

    def _on_done(self, download_id: int, _task: asyncio.Task[None]) -> None:
        self._tasks.pop(download_id, None)
        self._live.pop(download_id, None)
        self.notify()

    # --- jedno stahování --------------------------------------------------------

    async def _run(self, item: Download) -> None:
        attempt = item.attempts + 1
        self._db.update(
            item.id,
            status=Status.RESOLVING,
            attempts=attempt,
            error=None,
            started_at=item.started_at or now_iso(),
        )
        try:
            plugin = self._registry.by_name(item.host) or self._registry.for_url(item.url)
            if plugin is None:
                raise PermanentError("Tento odkaz zatím neumím stáhnout")
            async with self._client_factory() as client:
                resolved = await plugin.resolve(item.url, client)
                await self._transfer(item, resolved, client)
        except asyncio.CancelledError:
            reason = self._stop_reason.pop(item.id, None)
            if reason is None:
                # zastavení serveru – položka zůstane ve frontě a po startu naváže
                self._sync_size(item)
                self._db.update(item.id, status=Status.QUEUED)
                raise
            # záměrné zastavení uživatelem (pauza / zrušení / odebrání)
            current = asyncio.current_task()
            if current is not None:
                current.uncancel()
            self._apply_stop(item, reason)
        except PermanentError as exc:
            self._fail(item, exc.message)
        except TemporaryError as exc:
            self._retry_or_fail(item, attempt, exc.message)
        except httpx2.TimeoutException:
            self._retry_or_fail(item, attempt, "Vypršel časový limit spojení")
        except httpx2.TransportError as exc:
            self._retry_or_fail(item, attempt, f"Chyba sítě ({type(exc).__name__})")
        except OSError as exc:
            self._fail(item, f"Chyba zápisu na disk: {exc.strerror or exc}")
        except Exception:
            log.exception("Neočekávaná chyba při stahování #%d", item.id)
            self._fail(item, "Neočekávaná chyba – podrobnosti jsou v logu serveru")

    async def _transfer(
        self, item: Download, resolved: ResolvedFile, client: httpx2.AsyncClient
    ) -> None:
        target = Path(item.target_dir)
        problem = (
            self._target_check(target)
            if self._target_check
            else (None if target.is_dir() else "Cílová složka neexistuje")
        )
        if problem:
            raise TemporaryError(f"Cíl {target.name or target}: {problem}")
        part = part_path(target, item.id)
        offset = part.stat().st_size if part.exists() else 0

        headers = dict(resolved.headers)
        if offset:
            headers["Range"] = f"bytes={offset}-"

        async with client.stream("GET", resolved.url, headers=headers) as resp:
            if resp.status_code == 416 and offset:
                m = _CONTENT_RANGE_UNSATISFIED.match(resp.headers.get("content-range", ""))
                total_416 = int(m.group(1)) if m else item.size_total
                if total_416 == offset and item.filename:
                    self._finish(item, part, item.filename, offset)
                    return
                part.unlink(missing_ok=True)
                raise TemporaryError("Server odmítl navázání – soubor se stáhne znovu od začátku")
            _raise_for_status(resp.status_code)

            total: int | None
            if resp.status_code == 206:
                m2 = _CONTENT_RANGE.match(resp.headers.get("content-range", ""))
                if not m2 or int(m2.group(1)) != offset:
                    part.unlink(missing_ok=True)
                    raise TemporaryError("Server navázal na špatném místě – stáhne se znovu")
                total = None if m2.group(3) == "*" else int(m2.group(3))
            else:
                offset = 0  # server Range nepodporuje → od začátku
                length = resp.headers.get("content-length")
                total = int(length) if length and length.isdigit() else None

            name = item.filename or sanitize_filename(
                filename_from_content_disposition(resp.headers.get("content-disposition"))
                or resolved.filename
                or filename_from_url(str(resp.url))
                or filename_from_url(item.url),
                fallback=f"soubor-{item.id}",
            )

            if total is not None:
                need = total - offset
                free = shutil.disk_usage(target).free
                if free < need:
                    raise PermanentError(
                        "Na cílovém disku není dost místa "
                        f"(potřeba {format_bytes(need)}, volno {format_bytes(free)})"
                    )

            self._db.update(
                item.id,
                status=Status.DOWNLOADING,
                filename=name,
                size_total=total,
                size_done=offset,
            )
            live = self._live[item.id] = _Live()
            done = offset
            live.add(self._clock(), done)
            last_persist = self._clock()
            with part.open("ab" if offset else "wb") as f:
                async for chunk in resp.aiter_raw(self._chunk_size):
                    f.write(chunk)
                    done += len(chunk)
                    now = self._clock()
                    live.add(now, done)
                    if now - last_persist >= self._persist_interval:
                        self._db.update(item.id, size_done=done)
                        last_persist = now

        if total is not None and done < total:
            self._db.update(item.id, size_done=done)
            raise TemporaryError("Spojení se přerušilo před koncem souboru")
        self._finish(item, part, name, done)

    # --- výsledky ---------------------------------------------------------------

    def _finish(self, item: Download, part: Path, name: str, size: int) -> None:
        final = unique_path(part.parent, name)
        os.replace(part, final)
        self._retry_at.pop(item.id, None)
        self._db.update(
            item.id,
            status=Status.COMPLETED,
            filename=final.name,
            size_done=size,
            size_total=size,
            error=None,
            finished_at=now_iso(),
        )
        log.info("Staženo #%d → %s (%s)", item.id, final, format_bytes(size))

    def _fail(self, item: Download, message: str) -> None:
        self._retry_at.pop(item.id, None)
        self._sync_size(item)
        self._db.update(item.id, status=Status.FAILED, error=message, finished_at=now_iso())
        log.warning("Stahování #%d selhalo: %s", item.id, message)

    def _retry_or_fail(self, item: Download, attempt: int, message: str) -> None:
        if attempt >= self.max_attempts:
            self._fail(item, f"{message} (po {attempt} pokusech)")
            return
        delay = self._retry_delays[min(attempt - 1, len(self._retry_delays) - 1)]
        self._retry_at[item.id] = self._clock() + delay
        self._sync_size(item)
        self._db.update(
            item.id,
            status=Status.QUEUED,
            error=f"{message} – pokus {attempt + 1} z {self.max_attempts} za {delay:g} s",
        )
        log.info("Stahování #%d: %s, další pokus za %g s", item.id, message, delay)

    def _sync_size(self, item: Download) -> None:
        part = part_path(Path(item.target_dir), item.id)
        with contextlib.suppress(OSError):
            self._db.update(item.id, size_done=part.stat().st_size)
