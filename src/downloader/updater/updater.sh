#!/bin/sh
# NAS Downloader – pomocný kontejner pro automatické aktualizace.
#
# Běží v obrazu docker:cli s přístupem k /var/run/docker.sock a se složkou projektu
# připojenou jako /project (lze změnit proměnnou PROJECT_DIR). Aplikace mu skript sama zapisuje do /project/config/update/,
# takže se s novou verzí aplikace aktualizuje i on.
#
# Komunikace přes soubory (žádný síťový port):
#   info.env     ← updater: že běží, kdy naposledy a jaký obraz aplikace používá
#   request.env  → aplikace: žádost o instalaci (VERSION, CONTAINER, REGISTRY_USER, REGISTRY_TOKEN)
#   status.env   ← updater: PHASE=pulling|installing|done|error, VERSION, MESSAGE, TIME

PROJECT_DIR=${PROJECT_DIR:-/project}
DIR="$PROJECT_DIR/config/update"
CONTAINER_DEFAULT=nas-downloader

status() {
    # $1 fáze, $2 zpráva
    printf 'PHASE=%s\nVERSION=%s\nMESSAGE=%s\nTIME=%s\n' "$1" "$VERSION" "$2" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$DIR/status.env.tmp"
    mv "$DIR/status.env.tmp" "$DIR/status.env"
    echo "[updater] $1 $VERSION $2"
}

label() {
    docker inspect "$1" --format "{{ index .Config.Labels \"$2\" }}" 2>/dev/null
}

compose_file() {
    for f in compose.yaml compose.yml docker-compose.yaml docker-compose.yml; do
        if [ -f "$PROJECT_DIR/$f" ]; then echo "$PROJECT_DIR/$f"; return 0; fi
    done
    return 1
}

install() {
    CONTAINER=${CONTAINER:-$CONTAINER_DEFAULT}
    IMAGE_REF=$(docker inspect "$CONTAINER" --format '{{.Config.Image}}' 2>/dev/null)
    if [ -z "$IMAGE_REF" ]; then status error "Kontejner $CONTAINER nenalezen"; return; fi

    status pulling "Stahuji novou verzi"
    if [ -n "$REGISTRY_TOKEN" ]; then
        if ! printf '%s' "$REGISTRY_TOKEN" | docker login ghcr.io -u "$REGISTRY_USER" --password-stdin >/dev/null 2>&1; then
            status error "Přihlášení do registru ghcr.io selhalo – zkontroluj token"; return
        fi
    fi
    if ! docker pull "$IMAGE_REF" >/dev/null 2>&1; then
        status error "Stažení obrazu $IMAGE_REF selhalo"; return
    fi

    PROJECT=$(label "$CONTAINER" com.docker.compose.project)
    WORKDIR=$(label "$CONTAINER" com.docker.compose.project.working_dir)
    SERVICE=$(label "$CONTAINER" com.docker.compose.service)
    FILE=$(compose_file)
    if [ -z "$PROJECT" ] || [ -z "$WORKDIR" ] || [ -z "$SERVICE" ] || [ -z "$FILE" ]; then
        status error "Projekt docker compose se nepodařilo najít"; return
    fi

    status installing "Instaluji a restartuji aplikaci"
    if docker compose -p "$PROJECT" --project-directory "$WORKDIR" -f "$FILE" up -d --no-deps "$SERVICE" >/dev/null 2>&1; then
        status done "Hotovo"
    else
        status error "Restart aplikace selhal – spusť projekt ručně v Container Manageru"
    fi
}

mkdir -p "$DIR"
echo "[updater] běží, sleduji $DIR"
while true; do
    CONTAINER=$CONTAINER_DEFAULT
    IMAGE_REF=$(docker inspect "$CONTAINER" --format '{{.Config.Image}}' 2>/dev/null)
    printf 'UPDATER=1\nIMAGE_REF=%s\nTIME=%s\n' "$IMAGE_REF" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$DIR/info.env"
    if [ -f "$DIR/request.env" ]; then
        VERSION= ; REGISTRY_USER= ; REGISTRY_TOKEN=
        # soubor zapisuje jen aplikace a hodnoty předem ověřuje (verze, jméno, token)
        . "$DIR/request.env"
        rm -f "$DIR/request.env"
        install
        REGISTRY_TOKEN=
    fi
    # UPDATER_ONCE=1 – jen jeden průchod (testy)
    if [ -n "$UPDATER_ONCE" ]; then break; fi
    sleep 5
done
