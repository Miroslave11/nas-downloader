"""Testovací HTTP server v paměti (httpx2.MockTransport) s podporou Range a poruch."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

import httpx2

PAYLOAD = bytes(range(256)) * 4000  # ~1 MB


class _Body(httpx2.AsyncByteStream):
    def __init__(self, server: FakeServer, data: bytes, fail: bool) -> None:
        self._server = server
        self._data = data
        self._fail = fail

    async def __aiter__(self) -> AsyncIterator[bytes]:
        step = 64 * 1024
        for i in range(0, len(self._data), step):
            if self._server.gate is not None:
                await self._server.gate.wait()
            if self._server.chunk_delay:
                await asyncio.sleep(self._server.chunk_delay)
            if self._fail and i >= self._server.fail_after:
                raise httpx2.ReadError("spojení přerušeno (test)")
            self._server.sent += len(self._data[i : i + step])
            yield self._data[i : i + step]


@dataclass
class FakeServer:
    payload: bytes = PAYLOAD
    supports_range: bool = True
    filename: str | None = "ukazka.zip"
    status: int = 200
    fail_after: int = 0
    fail_times: int = 0
    chunk_delay: float = 0.0
    gate: asyncio.Event | None = None
    requests: list[httpx2.Request] = field(default_factory=list)
    sent: int = 0
    in_flight: int = 0
    max_in_flight: int = 0

    async def handler(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if self.status != 200:
            return httpx2.Response(self.status)
        size = len(self.payload)
        headers: dict[str, str] = {}
        if self.filename:
            headers["content-disposition"] = f'attachment; filename="{self.filename}"'
        rng = request.headers.get("range")
        if rng and self.supports_range:
            start = int(rng.split("=", 1)[1].split("-", 1)[0])
            if start >= size:
                return httpx2.Response(416, headers={"content-range": f"bytes */{size}"})
            body = self.payload[start:]
            headers["content-range"] = f"bytes {start}-{size - 1}/{size}"
            code = 206
        else:
            body = self.payload
            code = 200
        headers["content-length"] = str(len(body))
        fail = self.fail_times > 0
        if fail:
            self.fail_times -= 1
        return httpx2.Response(code, headers=headers, stream=_Body(self, body, fail))

    def client(self) -> httpx2.AsyncClient:
        return httpx2.AsyncClient(transport=httpx2.MockTransport(self.handler))
