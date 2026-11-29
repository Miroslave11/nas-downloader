#!/bin/sh
# Spouští aplikaci pod uživatelem PUID:PGID (na Synology typicky 1026:100),
# aby stažené soubory patřily tvému uživateli a byly vidět ve sdílených složkách.
set -eu

PUID="${PUID:-1000}"
PGID="${PGID:-1000}"

if [ "$(id -u)" = "0" ]; then
    mkdir -p "$CONFIG_DIR" "$DATA_DIR"
    # Jen složka s nastavením – data (sdílené složky) se rekurzivně nemění.
    chown "$PUID:$PGID" "$CONFIG_DIR"
    exec setpriv --reuid="$PUID" --regid="$PGID" --clear-groups -- "$@"
fi

exec "$@"
