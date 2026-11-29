# Implementační plán V1

> Stav: přírůstky 1–12 hotové (2026-11-27). Ruční ověření uživatelem: přírůstky 1–2;
> přírůstky 3–12 čekají na závěrečný průchod (krok 6).

## Pracovní postup u každého přírůstku

```
 větev prirustek/NN-nazev ─► kód + automatické testy ─► push ─► CI (lint, typy, testy,
 obraz ghcr.io/…/downloader:dev) ─► ruční test (PC a/nebo NAS) ─► tvoje OK ─► merge do main
```

- Do `main` se přírůstek dostane **až po tvém potvrzení**, že funguje.
- Lokální test na PC: `docker compose up` (Docker Desktop) nebo `python -m downloader` → `http://localhost:8080`.
- Test na NAS: v Container Manageru stáhnout obraz `:dev` a restartovat projekt.
- Každý přírůstek doplní `CHANGELOG.md` (sekce Unreleased) a příslušnou kapitolu dokumentace.
- Testovací data jsou vždy vymyšlená (žádné reálné cesty, účty, e-maily).

## Krok 4 (před přírůstky) – Repo + CI

- Soukromé repo `nas-downloader`, větev `main`, popis „Stahování souborů z Fastshare a přímých
  odkazů na Synology NAS – webové rozhraní a doplněk do Chrome“. Licence: vybereme spolu.
- `.gitignore` (config, data, `.env`, `*.har`), kostra projektu, `pyproject.toml`.
- GitHub Actions: `ruff` (lint), `mypy` (typy), `pytest` (testy), `eslint` (doplněk),
  build Docker obrazu, sken osobních dat (`gitleaks` + vlastní vzory).
- **Ověření:** zelené CI na prvním commitu.

---

## Přírůstky

| # | Přírůstek | Co přesně dělá | Automatické testy | Jak ověříš ručně |
|---|---|---|---|---|
| 1 | **Kostra serveru + nasazení na Synology** | FastAPI app, `/api/health`, verze, prázdná stránka „Downloader vX“, `docker-compose.yml`, svazky `/config` a `/data`, CI publikuje obraz `:dev` | test `/api/health`, build obrazu | Lokálně otevřít `http://localhost:8080`. Na Synology založit projekt v Container Manageru podle návodu, otevřít `http://<nas>:8080`, restartovat NAS → běží dál. |
| 2 | **Jádro stahování (přímé odkazy)** | API pro přidání odkazu, fronta v SQLite, správce stahování (`.part`, HTTP Range, opakování s pauzou, limit souběžnosti), plugin `direct`, jednoduchý seznam v UI | testy proti lokálnímu testovacímu HTTP serveru: celé stažení, navázání po přerušení, výpadek, 404, kolize názvu | Přidat veřejný testovací soubor (~100 MB). Během stahování restartovat kontejner → naváže, nestahuje od nuly. Soubor je v `/data`. |
| 3 | **Fronta v UI** | Obrazovka „Fronta“ podle mockupu: vložení více odkazů, průběh/rychlost/čas živě (SSE), pauza, pokračovat, zrušit, zkusit znovu, odebrat | testy API akcí a přechodů stavového automatu | Vložit 3 odkazy najednou, limit 2 → třetí čeká. Vyzkoušet všechna tlačítka. Průběh se hýbe bez obnovení stránky. |
| 4 | **Cíle uložení + Stáhnout do PC** | Správa cílů v Nastavení (jméno → složka `/data/…`), výběr cíle při přidání, výchozí cíl, tlačítko „⬇ do tohoto PC“, návod na připojení sdílené složky PC v DSM | testy: neplatná cesta, únik mimo `/data` (`../`), kolize názvů | Na NAS: dva cíle (sdílená složka NAS + připojená složka PC). Stáhnout do každého. U hotové položky stáhnout soubor do PC přes prohlížeč. |
| 5 | **Přístup a uživatelé** | Přístupový klíč domácnosti (nastavení při prvním spuštění), přihlašovací obrazovka (klíč + jméno), jméno u každé položky, filtr „Jen moje“ | testy: bez klíče 401, špatný klíč, klíč se neukládá v čitelné podobě | Na dvou PC (nebo dvou prohlížečích) přihlásit dva uživatele. Každý přidá stahování. Filtr „Jen moje“ funguje. Bez klíče se nic nezobrazí. |
| 6 | **Fastshare** | a) **Průzkum:** podle mého návodu zachytíš v prohlížeči (F12 → Síť) přihlášení a stažení, citlivé údaje odstraní skript. b) **Plugin:** přihlášení, stav účtu (kredit) v Nastavení, převod odkazu na soubor, název a velikost, srozumitelné chyby (špatné heslo, málo kreditu, soubor smazán) | testy proti vymyšleným HTML ukázkám (fixtures) odvozeným ze struktury stránek | Zadat účet v Nastavení → zobrazí se stav účtu. Přidat skutečný odkaz Fastshare → stáhne se s původním názvem plnou rychlostí. Špatné heslo → jasná hláška. |
| 7 | **Historie** | Obrazovka „Historie“: dokončené a neúspěšné položky, hledání podle názvu, filtr uživatele, odebrání záznamu, „znovu stáhnout“ | testy filtrů a stránkování | Několik stažení → objeví se v Historii. Hledání a filtr fungují. Odebrání záznamu nesmaže soubor. |
| 8 | **Chrome doplněk – základ** | Nastavení doplňku (adresa serveru, klíč, jméno, test spojení), kontextové menu „Stáhnout na NAS“ na odkazu, popup: přidat aktuální stránku nebo vložené odkazy, výběr cíle, mini přehled fronty | eslint, testy pomocných funkcí | Nainstalovat doplněk (režim pro vývojáře). Pravým tlačítkem na odkaz Fastshare → objeví se ve frontě na NAS. Popup ukazuje frontu. |
| 9 | **Doplněk – notifikace a verze** | Upozornění „Přidáno“ / „Dokončeno“ / „Chyba“, odznak s počtem aktivních stažení, server nabízí zip doplňku ke stažení, doplněk hlásí „Je nová verze doplňku“ | testy porovnání verzí | Dokončení stahování → notifikace ve Windows. Odznak se mění. Po zvýšení verze na serveru doplněk ukáže upozornění s odkazem. |
| 10 | **Vydávací pipeline** | Tag `vX.Y.Z` → testy → multi-arch obraz (amd64 + arm64) `:X.Y.Z` a `:latest` → GitHub Release s changelogem a zipem doplňku | CI samo, kontrola, že verze v kódu = tag | Vydám testovací `v0.10.0`. Na NAS přepneš projekt na `:latest` a ručně aktualizuješ. V UI je vidět verze 0.10.0. |
| 11 | **Automatické aktualizace** | Kontejner `updater`, stavový automat (idle → checking → available → downloading → installing → done / error), přepínač v Nastavení, „Zkontrolovat nyní“, pruh a okno „Instaluji…“, hláška „Aktualizováno na X.Y.Z“, instalace jen když nic nestahuje, ve vývoji vypnuto | testy stavového automatu a porovnání verzí (simulovaný GitHub) | `v0.11.0` nainstaluješ **ručně** (první verze s updaterem). Pak vydám `v0.11.1` → NAS se sám aktualizuje. Zkontroluješ pruh, hlášku a to, že rozpracované stahování navázalo. |
| 12 | **Dokumentace a kontroly** | README (rozcestník), uživatelský návod, přehled funkcí, technická dokumentace s ASCII diagramy, vývoj a vydání (včetně „co zkontrolovat po dvou letech“), Známá omezení, CHANGELOG. CI: kontrola odkazů v dokumentaci a skenování osobních dat v repu i historii | link-check, sken osobních dat | Projdeš návod jako nový uživatel: podle něj zvládneš instalaci na NAS a doplněk bez mé pomoci. |

## Po přírůstcích

- **Krok 6 – Finální průchod:** celý scénář end-to-end (čistá instalace, Fastshare, doplněk, více uživatelů,
  restart NAS, aktualizace).
- **Krok 7 – Vydání:** tag `v1.0.0`, GitHub Release, stručný changelog.
