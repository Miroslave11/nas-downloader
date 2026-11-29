"""Vstupní bod: `python -m downloader` spustí webový server."""

from __future__ import annotations

import logging
import sys

import uvicorn

from downloader.app import create_app
from downloader.config import ConfigError, Settings


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        settings = Settings.from_env()
    except ConfigError as exc:
        logging.getLogger("downloader").error("Chybné nastavení: %s", exc)
        return 2
    uvicorn.run(
        create_app(settings),
        host=settings.host,
        port=settings.port,
        log_level="info",
        proxy_headers=False,
        # otevřená SSE spojení nesmí blokovat vypnutí (docker stop dává 10 s)
        timeout_graceful_shutdown=3,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
