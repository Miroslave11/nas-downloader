# Metaplán – architektura V1 (návrh)

> Původní návrh z kroku 1. Skutečná podoba (např. webové rozhraní bez Alpine.js, updater
> řízený soubory v `config/update/`) je popsaná v [technické dokumentaci](technicka-dokumentace.md).

## Přehled

```
  Domácí síť
 ┌──────────────────────────┐        ┌──────────────────────────────────────────────┐
 │ PC 1..n                  │        │ Synology NAS – Docker (Container Manager)    │
 │                          │        │                                              │
 │  Prohlížeč ── web UI ────┼─HTTP──►│  ┌────────────── app (Python/FastAPI) ─────┐ │
 │                          │  :8080 │  │ REST API + SSE (průběh)                 │ │
 │  Chrome doplněk ─────────┼─HTTP──►│  │ Web UI (statické soubory)               │ │
 │  (kontext. menu, popup)  │        │  │ Fronta + správce stahování (asyncio)    │ │
 └──────────────────────────┘        │  │ Pluginy hostingů: fastshare | direct    │ │
                                     │  │ Kontrola verzí (GitHub Releases API)    │ │
                                     │  └───┬─────────────┬──────────────┬────────┘ │
                                     │      │SQLite       │soubory       │HTTP      │
                                     │  /config      /data/<cíl>    ┌────▼───────┐  │
                                     │                (NAS, SMB PC) │ updater    │  │
                                     │                              │ docker.sock│  │
                                     │                              │ compose up │  │
                                     │                              └────┬───────┘  │
                                     └───────────────────────────────────┼──────────┘
                                                                         │ pull
                     Internet: fastshare / přímé odkazy        GitHub: Releases + GHCR
```

## Komponenty

| Komponenta | Úloha | Technologie |
|---|---|---|
| **app** | API, web UI, fronta, stahování, pluginy hostingů, nastavení, kontrola verzí | Python 3.12, FastAPI, uvicorn, httpx (async), SQLite |
| **Web UI** | Fronta, přidání odkazů, historie, Nastavení, pruh aktualizace | HTML + CSS + Alpine.js (přibalený, bez CDN a bez build kroku) |
| **updater** | Na pokyn z app stáhne nový obraz a restartuje app (`docker compose pull && up -d`) | malý Python kontejner + docker CLI, přístup k `docker.sock` |
| **Chrome doplněk** | Kontextové menu, popup, nastavení, notifikace, kontrola nové verze doplňku | JavaScript, Manifest V3 |
| **CI/CD** | lint, typy, testy; při tagu: multi-arch obraz → GHCR, GitHub Release + zip doplňku | GitHub Actions, ruff, mypy, pytest, eslint |

## Klíčové principy

- **Pluginy hostingů** – rozhraní `HostPlugin` (`umí(url)`, `přihlásit()`, `vyřešit(url) → přímý odkaz + název`).
  V1: `fastshare`, `direct`. Další hosting = nový soubor, bez zásahu do jádra.
- **Stahování** – `.part` soubor + HTTP Range pro navázání, opakování s rostoucí pauzou,
  limit souběžných stahování, po dokončení přejmenování na cílový název (kolize → `název (2).ext`).
- **Průběh v reálném čase** – Server-Sent Events do UI; doplněk se ptá v intervalu.
- **Přístup** – společný přístupový klíč (hlavička / cookie), jméno uživatele u každé položky.
  Tajné údaje (heslo Fastshare, GitHub token) jen v `/config` na NAS, API je nikdy nevrací, nelogují se.
- **Cíle uložení** – složky připojené do kontejneru jako `/data/<jméno>` (sdílená složka PC
  se připojí v DSM jako „Vzdálená složka“ a pak do kontejneru). „Stáhnout do tohoto PC“
  = endpoint, který soubor pošle prohlížeči.
- **Vývoj vs. provoz** – `APP_ENV=dev` vypíná aktualizace; lokálně běží i bez Dockeru.

## Datový model (SQLite)

```
download                          target                 setting
─────────────────────────         ──────────────────     ──────────────────
id            PK                  id         PK          key    PK
url                               name                   value
host          fastshare|direct    path  (/data/…)        (max_concurrent, auto_update,
filename                          is_default              fastshare_user, …)
target_id     FK → target
status        (viz automat)                              secrets: /config/secrets.json
size_total, size_done                                    (heslo Fastshare, GitHub token)
error, attempts
user_name
created_at, started_at, finished_at
```

### Stavový automat stahování

```
 queued ─► resolving ─► downloading ─► completed
   ▲           │            │  ▲
   │           ▼            ▼  │
   └──retry── failed ◄──────┤ paused
                            ▼
                         canceled
```

### Stavový automat aktualizace

```
 disabled (dev / vypnuto v Nastavení)

 idle ─► checking ─► up_to_date ─► idle
            │
            ▼
        available ─► downloading (pull) ─► installing (restart) ─► done ("Aktualizováno na X.Y.Z")
            │               │                     │
            └───────────────┴──────► error ◄──────┘
```

Automatický režim: kontrola každých 6 h, instalace jen ve chvíli, kdy neběží žádné stahování
(nebo po uplynutí limitu – rozpracovaná stahování po restartu navážou).

## Vydání a aktualizace

```
 git tag v1.2.0 ─► GitHub Actions ─► test ─► obraz ghcr.io/<účet>/downloader:1.2.0 (+latest)
                                         └─► GitHub Release (changelog, downloader-extension.zip)
 NAS app: GitHub API "latest release" > moje verze?  ─► updater: compose pull + up -d
```

## Rizika

- **Fastshare** nemá veřejné API → plugin čte web; první přírůstek ověří přihlášení a stažení na reálném účtu.
- **docker.sock** dává updateru plnou moc nad Dockerem na NAS → updater je minimální, poslouchá jen na interní síti compose.
- **Soukromé GHCR** → NAS potřebuje token `read:packages`.
