"""Smaže přístupový klíč (při zapomenutí). Fronta, cíle a nastavení zůstanou.

Použití v kontejneru:  python -m downloader.reset_key
Při dalším otevření aplikace se nastaví nový klíč jako při prvním spuštění.
"""

from __future__ import annotations

import os
import sys

from downloader.app import DB_FILENAME
from downloader.auth import KEY_HASH, SESSION_SECRET
from downloader.config import Settings
from downloader.db import Database


def main() -> int:
    settings = Settings.from_env()
    path = settings.config_dir / DB_FILENAME
    if not path.is_file():
        print(f"Databáze {path} neexistuje – není co resetovat.")
        return 1
    db = Database(path)
    db.delete_setting(KEY_HASH)
    db.delete_setting(SESSION_SECRET)
    db.close()
    # spuštěno přes `docker exec` jako root → vrátit vlastníka souborů aplikaci
    if sys.platform != "win32" and os.geteuid() == 0:
        uid, gid = int(os.environ.get("PUID", "1000")), int(os.environ.get("PGID", "1000"))
        for f in settings.config_dir.glob(DB_FILENAME + "*"):
            os.chown(f, uid, gid)
    print("Přístupový klíč byl smazán. Otevři aplikaci a nastav nový.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
