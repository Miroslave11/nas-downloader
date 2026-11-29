# Vývoj a vydání

## Vývojové prostředí (Windows)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
cd extension; npm ci; cd ..
```

| Úkol | Příkaz |
|---|---|
| Spustit server lokálně | dvojklik `Spustit-Downloader.cmd` nebo `python -m downloader` |
| Lint a formát | `ruff check .` · `ruff format .` |
| Typy | `mypy` |
| Testy serveru | `pytest` |
| Lint a testy doplňku | `cd extension; npm run lint; npm test` |
| Lint webového rozhraní | `extension\node_modules\.bin\eslint --config extension\eslint.config.js src\downloader\web` |
| Kontrola osobních údajů | `python scripts/check_personal_data.py` |
| Shoda verzí | `python scripts/release_tools.py check` |
| Ikony doplňku | `python scripts/make_icons.py extension/icons` |

Lokálně běží server v režimu `dev`: data v `./config` a `./data`, API dokumentace na
`/api/docs`, automatické aktualizace vypnuté.

## Větve a přírůstky

```
 main ◄── merge --no-ff ── prirustek/NN-nazev ◄── commity
   │                           │
   │                           └─ každý push: CI (lint, typy, testy, sken údajů, Docker build)
   │                              a obraz ghcr.io/…/nas-downloader:dev
   └─ tag vX.Y.Z ──► workflow „Vydání“
```

## Vydání nové verze

1. Na `main` se vším, co má jít ven, a zeleným CI:

   ```powershell
   python scripts/release_tools.py bump 1.2.0
   ```

   Nastaví verzi v `src/downloader/__init__.py`, `extension/manifest.json`,
   `extension/package.json` a v `CHANGELOG.md` přesune sekci *Unreleased* pod `[1.2.0] – datum`.
2. Zkontroluj changelog (krátce, česky, pro uživatele), commitni `Vydání 1.2.0`.
3. `git tag v1.2.0` a `git push origin main v1.2.0`.
4. Workflow **Vydání**:
   - ověří, že tag = verze v kódu a že changelog má sekci verze,
   - pustí všechny testy a sken osobních údajů,
   - sestaví a nahraje obraz `ghcr.io/…/nas-downloader:1.2.0`, `:1.2` a `:latest` (amd64 + arm64),
   - vytvoří GitHub Release s poznámkami z changelogu, zipem doplňku a `docker-compose.yml`.
5. NAS s automatickými aktualizacemi si novou verzi do 6 hodin stáhne sám
   (nebo hned přes *Nastavení → Aktualizace → Zkontrolovat nyní*).

Číslování: `X.Y.Z` – Z oprava, Y nová funkce, X zásadní změna (např. nekompatibilní databáze).
Verze serveru a doplňku jsou vždy stejné.

## Kontroly kvality a soukromí

- `python scripts/check_personal_data.py` – sledované soubory; `--history` projde i celou historii
  gitu (přidané řádky všech commitů). Obojí běží v CI, k tomu Gitleaks.
- `python scripts/check_links.py` – relativní odkazy v dokumentaci vedou na existující soubory
  a nadpisy.
- Do repa nikdy: skutečné e-maily, hesla, tokeny, IP adresy, cesty k vlastním složkám, exporty
  z prohlížeče (`*.har`). Vlastní citlivé výrazy patří do `.personal-denylist` (je v `.gitignore`).
- Docker obraz obsahuje jen `src/`, doplněk a `CHANGELOG.md` (viz `.dockerignore`) – žádná data
  z `config/` ani `data/`.

### Zveřejnění repozitáře

Repozitář je veřejný od verze 0.17.0 (bez licence – všechna práva vyhrazena). Původní vývojová
historie zůstala v soukromém archivu; veřejné repo začíná jedním úvodním commitem. Kdyby bylo
potřeba zveřejnit jiné soukromé repo, postup čisté historie byl:

1. `python scripts/check_personal_data.py --history` a Gitleaks bez nálezu.
2. Vybrat licenci.
3. Nové prázdné repo, do něj **jeden úvodní commit** s aktuálním stavem (bez historie).
4. Znovu sken nového repa, teprve pak přepnout na veřejné.

## Co zkontrolovat po dvou letech

Když se k projektu vrátíš po delší době, projdi v tomto pořadí:

| Co | Proč / jak |
|---|---|
| **Veřejný obraz** | Balíček `nas-downloader` na GitHubu musí zůstat *Public* (Package settings) – jinak NAS nic nestáhne. Kdo používá soukromou kopii s tokenem: tokeny expirují, vytvoř nový `read:packages`, `docker login ghcr.io` na NAS a zadej ho v Nastavení. |
| **Fastshare plugin** | Web Fastshare se mohl změnit. Test: Nastavení → Fastshare → Ověřit; stáhnout malý soubor. Úpravy jen v `hosts/fastshare.py` + testy `tests/test_fastshare.py`. |
| **Python** | `python:3.12-slim` – podpora 3.12 končí v říjnu 2028. Přechod: `Dockerfile`, `pyproject.toml` (`requires-python`, `target-version`), CI `python-version`. |
| **Závislosti** | `pip install -U -e ".[dev]"`, `npm update` v `extension/`, pak všechny testy. Hlídat změny API `fastapi`, `httpx2`, `uvicorn`. |
| **GitHub Actions** | Verze akcí (`actions/checkout@v4`, `docker/*-action@v*`) a `ubuntu-latest`; kvóty úložiště artefaktů. |
| **Obraz `docker:cli` (updater)** | Nová major verze Dockeru na NAS vs. klient v updateru; případně připnout verzi v compose. |
| **DSM / Container Manager** | Nová verze DSM může změnit názvy menu v návodu nebo umístění compose souboru (`compose.yaml`). |
| **Chrome a Manifest V3** | Změny pravidel pro ručně instalované doplňky, `minimum_chrome_version`. |
| **Databáze** | Záloha `/config/downloader.db` před velkou změnou; migrace jen přidáváním do `MIGRATIONS`. |
| **Claude Code a předplatné (AI)** | Token z `claude setup-token` platí 1 rok (Nastavení → AI ukáže datum). Verze CLI je připnutá v `Dockerfile` (`CLAUDE_CODE_VERSION`) – zvyš ji a ověř přepínače `claude -p` (`--tools ""`, `--json-schema`, `--strict-mcp-config`) v `links/ai.py`. Zkontroluj, zda podmínky Anthropicu pro použití předplatného ve skriptech platí stejně. |
| **Dokumentace** | `python scripts/check_links.py`, projít „Známá omezení“ a tuto tabulku. |
