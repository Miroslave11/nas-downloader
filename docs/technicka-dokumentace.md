# Technická dokumentace

## Architektura

```
  Domácí síť
 ┌──────────────────────────┐        ┌───────────────────────────────────────────────────┐
 │ PC                       │        │ Synology NAS – Docker (Container Manager)         │
 │                          │  HTTP  │                                                   │
 │  Prohlížeč (web UI) ─────┼──8080─►│  nas-downloader  (Python 3.12, FastAPI, uvicorn)  │
 │   └ SSE /api/events ◄────┼────────│   ├ api/        REST + SSE                        │
 │                          │        │   ├ manager     fronta, stahování (asyncio)       │
 │  Chrome doplněk ─────────┼──8080─►│   ├ hosts/      pluginy: fastshare, direct        │
 │   (Bearer klíč)          │        │   ├ update      stavový automat aktualizací       │
 └──────────────────────────┘        │   └ web/        statické HTML/CSS/JS              │
                                     │        │ /config             │ /data/<cíl>        │
                                     │        ▼                     ▼                    │
                                     │   downloader.db         sdílené složky NAS,       │
                                     │   secrets.json (0600)   složky PC (CIFS)          │
                                     │   update/*.env ◄──────┐                           │
                                     │                       │ soubory                   │
                                     │  nas-downloader-updater (docker:cli)              │
                                     │   └ docker.sock: pull + compose up -d             │
                                     └───────────────────────┼───────────────────────────┘
                                                             │
   Internet: fastshare.cloud, přímé odkazy       GitHub: Releases, ghcr.io (obraz)
```

## Moduly (`src/downloader/`)

| Modul | Odpovědnost |
|---|---|
| `__main__.py` | spuštění uvicornu, `timeout_graceful_shutdown` 3 s |
| `config.py` | `Settings` z proměnných prostředí |
| `app.py` | sestavení FastAPI, životní cyklus (DB, správce, aktualizace), statické soubory |
| `db.py` | SQLite + migrace (`PRAGMA user_version`), tabulky `downloads`, `targets`, `settings` |
| `models.py` | `Status`, `Download` |
| `manager.py` | plánovač, souběžnost, přenos (Range), opakování, akce uživatele |
| `files.py` | názvy souborů, `Content-Disposition`, kolize, `.part` |
| `targets.py` | cíle uložení, značka `.nas-downloader`, kontrola dostupnosti |
| `hosts/` | `HostPlugin` (`matches`, `resolve`), `DirectPlugin`, `FastsharePlugin` |
| `auth.py` | klíč (scrypt), podepsaná cookie, omezení pokusů |
| `secrets_store.py` | `/config/secrets.json` (heslo Fastshare, GitHub token) |
| `update.py` | automat aktualizací, dotaz na registr, komunikace s updaterem |
| `updater/updater.sh` | skript pomocného kontejneru |
| `reset_key.py` | smazání zapomenutého klíče |
| `links/rules.py` | hromadné odkazy: rozbor názvů, seskupení, předvýběr, duplicity |
| `links/details.py` | podrobnosti ze stránek souborů Fastshare: rozlišení, zvuk, hodnocení, komentáře |
| `links/ai.py` | `ClaudeRunner` – bezpečné spuštění `claude -p` s tokenem předplatného |
| `links/refine.py` | prompt, JSON schéma, sloučení výsledku AI s pravidly |
| `links/config.py` | nastavení AI a preferencí kvality |
| `api/*` | REST: `auth`, `downloads`, `history`, `targets`, `fastshare`, `extension`, `update`, `links`, `ai` |
| `web/*` | stránky Fronta, Historie, Nastavení (podstránky přes `#stahovani`, `#vzhled`…), Přihlášení; `common.js` sdílené funkce a levé menu; `theme.js` vzhled (`data-theme` na `<html>`, volba v `localStorage`); barvy vzhledů jako proměnné CSS v `app.css` |

Doplněk: `extension/` (Manifest V3) – `src/background.js` (menu, sledování, upozornění),
`src/popup.*`, `src/options.*`, `src/api.js` (sdílené funkce, testované `node --test`),
`src/collect.js` (sběr odkazů vkládaný do stránky po kliknutí), `src/vyber.*` (okno výběru).

## Datový model

```
downloads                                  targets                    settings
──────────────────────────────────         ─────────────────────      ─────────────────
id           INTEGER PK                    id          INTEGER PK     key    TEXT PK
url          TEXT                          name        TEXT UNIQUE    value  TEXT
host         TEXT   (fastshare|direct)     path        TEXT  (rel.    ─ max_concurrent
status       TEXT   (viz automat)                       k /data)      ─ auto_update
target_dir   TEXT   (absolutní cesta)      is_default  INTEGER        ─ access_key_hash
target_id    INTEGER → targets.id          created_at  TEXT           ─ session_secret
filename, size_total, size_done,
error, attempts, user_name,                secrets.json: fastshare_login, fastshare_password,
created_at, started_at, finished_at                      registry_user, registry_token
```

Migrace: `db.MIGRATIONS[i]` se provede, když `user_version < i+1`. Nová verze schématu =
nový prvek seznamu (nikdy neměnit staré).

## Stavový automat stahování

```
            add                    resolve OK                konec dat
  ┌──────► queued ──► resolving ──────────────► downloading ─────────► completed
  │          ▲  │          │                      │  │
  │   retry  │  │ pause    │ chyba                │  │ pause
  │ (pauza)  │  ▼          ▼                      │  ▼
  │        paused ◄────────┼──────────────────────┘ paused ── resume ──► queued
  │                        │
  │      dočasná chyba ────┴─► queued (+ pauza 5/15/45/120 s)
  │      trvalá chyba / vyčerpané pokusy ──► failed ──┐
  │      cancel ──────────────────────────► canceled ─┤
  └──────────────── retry (uživatel) ─────────────────┘
  restart serveru: resolving/downloading → queued (.part zůstává)
```

## Hromadné odkazy a AI

```
 doplněk: klik → executeScript(collect.js) → {title, url, links[{url,text}]}
          → chrome.storage.session → karta vyber.html
 vyber.html ── POST /api/links/analyze ──► rules.prepare_items → group_items   (okamžitě)
            ── POST /api/links/details ──► details.fetch_details: stránky souborů (4 souběžně,
                                             mezipaměť 12 h) → apply_details → group_items
            ── POST /api/links/refine  ──► refine: prompt + JSON schéma
                                             └ ClaudeRunner: claude -p --tools "" --json-schema …
                                                 env: CLAUDE_CODE_OAUTH_TOKEN, CLAUDE_CONFIG_DIR=/config/claude
                                                 cwd: prázdná dočasná složka, timeout 90 s
                                           apply_ai (jen známá id, každé jednou) → group_items
            ── POST /api/downloads (vybrané url, target_id)
```

Podrobnosti (`links/details.py`) se čtou z veřejné stránky souboru bez přihlašování (použije se
jen už existující session). `analyze` i `refine` použijí to, co už je v mezipaměti, takže AI
dostane skutečné rozlišení a zvuk.

Id odkazu = pořadí v seznamu, který doplněk poslal; AI vrací jen atributy (titul, druh, série,
díl, kvalita, jazyk), nikdy adresy. Duplicity se AI neposílají a přebírají zařazení originálu.

## Stavový automat aktualizací

```
 disabled (APP_ENV=dev)

 idle ─► checking ─► up_to_date ─(6 h)─► checking
             │
             ├─► available ─(nic se nestahuje / 24 h / Instalovat teď)─► downloading
             │                                                              │ updater: pull
             │                                                              ▼
             │                                                          installing
             │                                                              │ compose up -d
             │                                                              ▼ (restart)
             │                                                            done ─(Zavřít)─► idle
             └──────────────────────────── error ◄──────────────────────────┘
```

Předávání s updaterem (`/config/update/`):

| Soubor | Zapisuje | Obsah |
|---|---|---|
| `updater.sh` | aplikace (při startu) | skript updateru – aktualizuje se s aplikací |
| `info.env` | updater (každých 5 s) | `IMAGE_REF`, `TIME` – „updater žije“ (< 120 s) |
| `request.env` | aplikace (0600) | `VERSION`, `CONTAINER`, `REGISTRY_USER`, `REGISTRY_TOKEN` (ověřené regexem; u veřejného obrazu prázdné) |
| `status.env` | updater | `PHASE` pulling/installing/done/error, `VERSION`, `MESSAGE` |

Updater: `docker login ghcr.io` (jen když je zadaný token; přes stdin) → `docker pull <obraz aplikace>` →
`docker compose -p <projekt> --project-directory <host. složka> -f /project/<compose> up -d
--no-deps <služba>` (projekt, složka a služba se čtou z labelů kontejneru).

## API (vše pod `/api`, JSON)

| Metoda a cesta | Přihlášení | Popis |
|---|---|---|
| `GET /health` | ne | stav serveru, verze, výchozí cíl |
| `GET /auth/status`, `POST /auth/setup`, `/auth/login`, `/auth/logout` | ne | přihlášení |
| `PUT /auth/me`, `POST /auth/change-key` | ano | jméno, změna klíče |
| `GET /downloads`, `POST /downloads` | ano | fronta, přidání odkazů (`urls`, `target_id`) |
| `GET /events` | ano | SSE – snímek fronty při změně |
| `POST /downloads/{id}/pause\|resume\|cancel\|retry`, `DELETE /downloads/{id}` | ano | akce |
| `POST /downloads/pause-all\|resume-all` | ano | hromadné akce |
| `GET /downloads/{id}/file` | ano | „Do tohoto PC“ |
| `GET /history`, `POST /history/{id}/redownload` | ano | historie |
| `GET/POST/PUT/DELETE /targets…`, `GET /folders` | ano | cíle uložení |
| `GET/PUT /settings` | ano | obecné nastavení |
| `GET/PUT/DELETE /fastshare`, `POST /fastshare/check` | ano | účet Fastshare |
| `GET /update`, `POST /update/check\|install\|ack`, `PUT /update/settings` | ano | aktualizace |
| `GET /extension`, `GET /extension/download`, `GET /changelog` | ne | doplněk, changelog |
| `POST /links/analyze`, `POST /links/details`, `POST /links/refine` | ano | hromadné odkazy: pravidla / podrobnosti ze stránek souborů / AI |
| `GET/PUT /ai`, `DELETE /ai/token`, `POST /ai/test` | ano | nastavení AI, ověření |

Přihlášení = cookie `dl_session` (web) nebo `Authorization: Bearer <klíč>` + `X-User-Name`
(doplněk, jméno URL-enkódované). V režimu `dev` je dokumentace na `/api/docs`.

## Bezpečnost

- Do internetu nevystavovat (HTTP bez TLS, jeden sdílený klíč).
- Tajné údaje jen v `/config` (DB s hashem klíče, `secrets.json` 0600); API je nevrací, nelogují se.
- Cesty cílů nesmí opustit `/data` (`normalize_path`), soubor „Do PC“ jen uvnitř `/data`.
- Doplněk má oprávnění jen k adrese serveru, kterou zadal uživatel (`optional_host_permissions`);
  stránku čte jen po kliknutí (`activeTab` + `scripting`).
- AI: Claude Code bez nástrojů, MCP a skillů, v prázdné složce, výstup podle JSON schématu,
  token jen v prostředí podprocesu; texty ze stránek se považují za nedůvěryhodná data.
- Kontejner aplikace běží pod `PUID:PGID` (ne root); updater má docker.sock, ale žádný port.
- CI: ruff (včetně bezpečnostních pravidel `S`), mypy strict, sken osobních údajů v souborech
  i historii, Gitleaks.

## Proměnné prostředí

| Proměnná | Výchozí (Docker) | Význam |
|---|---|---|
| `APP_ENV` | `prod` | `dev` vypne aktualizace, zapne `/api/docs` |
| `HOST`, `PORT` | `0.0.0.0`, `8080` | adresa serveru |
| `CONFIG_DIR`, `DATA_DIR` | `/config`, `/data` | data aplikace, cíle |
| `PUID`, `PGID` | `1000` | uživatel, pod kterým aplikace běží |
| `MAX_CONCURRENT`, `MAX_ATTEMPTS` | `3`, `5` | výchozí hodnoty (souběh jde měnit v Nastavení) |
| `EXTENSION_DIR`, `CHANGELOG_FILE` | `/app/extension`, `/app/CHANGELOG.md` | soubory v obrazu |
| `TZ` | `Europe/Prague` | časové pásmo |
| `DISABLE_AUTOUPDATER` | `1` | Claude Code se neaktualizuje sám (verze je v obrazu) |
