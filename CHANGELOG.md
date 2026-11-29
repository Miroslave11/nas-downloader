# Changelog

Formát vychází z [Keep a Changelog](https://keepachangelog.com/cs/1.1.0/),
verze podle [semantického verzování](https://semver.org/lang/cs/).

## [Unreleased]

## [0.18.0] – 2026-11-29

### Změněno
- **Nastavení** je v menu vlevo dole jako ozubené kolo vedle čísla verze. Na stránce
  Nastavení zůstávají podstránky v menu pod nadpisem.
- Fronta ukazuje jen **rozpracovaná** stahování. Hotová a zrušená z ní zmizí hned po
  dokončení (dřív až po 24 h) – najdeš je v Historii.
- Souhrn fronty píše jen „Stahuje se 1“ místo matoucího „1 z 3 souběžně“.

### Opraveno
- Na Synology už nesvítí planý poplach „Některá složka není zapisovatelná“. Kontroluje se
  výchozí cíl uložení, ne samotná složka /data (ta na NAS patří správci systému).

## [0.17.1] – 2026-11-29

### Opraveno
- Fronta: **ukazatele průběhu mají pevnou délku** – všechny lišty začínají i končí na stejném
  místě bez ohledu na délku údajů za nimi (procenta, velikost, rychlost, zbývající čas).
  Na telefonu jsou údaje pod lištou.

## [0.17.0] – 2026-11-29

### Změněno
- Projekt je **veřejný** a obraz aplikace `ghcr.io/miroslave11/nas-downloader` se stahuje
  **bez přihlášení**. Instalace na NAS už nepotřebuje GitHub token ani SSH.
- **Automatické aktualizace fungují bez tokenu.** Pole GitHub uživatel a token v Nastavení →
  Aktualizace jsou nepovinná – jen pro vlastní soukromou kopii projektu. Vymazáním jména
  se uložené přihlášení odstraní.
- README: upozornění k legálnímu použití, osobnímu použití AI přes předplatné a provozu jen
  v domácí síti; licence: všechna práva vyhrazena.

## [0.16.1] – 2026-11-29

### Opraveno
- Okno výběru hromadných odkazů posílalo do fronty **jiné odkazy, než byly zaškrtnuté**,
  když stránka obsahovala i jiné odkazy než soubory na Fastshare (např. odhlášení, žebříčky,
  záložky). Místo vybraných dílů se pak stáhly malé HTML stránky („logout.php“, „top3“,
  „reg“) a případně jiná verze dílu. Doplněk teď bere adresu přímo z rozboru serveru.

## [0.16.0] – 2026-11-28

### Změněno
- Webové rozhraní má **menu vlevo** místo horní lišty: Fronta (s počtem nedokončených
  stahování), Historie a Nastavení. Jméno uživatele a verze jsou dole v menu. Na telefonu
  se menu schová pod tlačítko ☰.
- **Nastavení** je rozdělené na podstránky: Stahování (souběžná stahování a cíle uložení),
  Fastshare, AI a hromadné odkazy, Vzhled, Přístup a doplněk, Aktualizace.

### Přidáno
- **Vzhledy**: Světlý (původní), Tmavý, Sklo a Tmavé sklo (průsvitné matné panely nad
  barevným pozadím). Volba platí v prohlížeči – každý člen domácnosti si zvolí svůj.
- **Podle systému** (výchozí zapnuto): v tmavém režimu Windows / telefonu se Světlý přepne
  na Tmavý a Sklo na Tmavé sklo.

## [0.15.0] – 2026-11-28

### Přidáno
- Okno výběru hromadných odkazů: u každé verze **zvuk** („stereo“, „prostorový 5.1“…)
  načtený ze stránky souboru na Fastshare, k tomu skutečné rozlišení, **hodnocení** palci
  (když ho stránka ukazuje) a **počet komentářů**. Po najetí myší na řádek se ukážou
  technické údaje (délka, kodeky, počet kanálů, zvukové stopy).
- Šipka **↗** u každé položky otevře stránku souboru na Fastshare v nové kartě (nepřepíná
  zaškrtnutí).
- Předvýběr i AI používají údaje ze stránek souborů (mají přednost před odhadem z názvu).
  Server je drží 12 h v mezipaměti; načítá nejvýš 200 stránek na okno, 4 souběžně.

### Opraveno
- Fastshare se přestěhoval na **fastshare.cloud**: přihlášení i stahování teď probíhá tam
  a adresy `fastshare.cz` / `fastshare.com` se převádějí automaticky (dřív by se přihlášení
  z `.cz` na novou doménu nepřeneslo).

## [0.14.0] – 2026-11-27

### Změněno
- Hromadné odkazy: **kvalita z náhledu** – doplněk posílá i text celé „karty“ kolem odkazu
  (délka, rozlišení, velikost), takže se kvalita pozná i tam, kde není v názvu souboru.
  Rozlišení `ŠířkaxVýška` se převádí na úroveň (1440x1080 → 1080p, 720x544 → 576p,
  576x432 → SD; počítá se i se širokoúhlými formáty). Náhled i název stejného souboru se
  spojí do jedné položky s nejlepším textem.
- **Prostorový zvuk**: rozpozná 5.1, 7.1, DTS, AC3 / Dolby Digital / DD+, Atmos, TrueHD
  (i v názvu souboru, např. `5-1`) a stereo; v rámci stejné úrovně kvality má přednost.
  Nastavení → AI a hromadné odkazy → **Preferovat prostorový zvuk** (výchozí zapnuto).
- Okno výběru ukazuje rozlišení a zvuk u každé verze; AI dostává rozlišení a zvuk z karty.
- Pravidla poznají díl i v zápisu „Název - 04 - Podtitul“.

## [0.13.1] – 2026-11-27

### Opraveno
- Nastavení → AI odmítalo token z `claude setup-token` („Token nevypadá jako výstup…“).
  Aplikace si teď token najde sama v celém vloženém výpisu – i když ho terminál zalomil na víc
  řádků nebo se zkopíroval s okolním textem. Pole pro token je víceřádkové.

## [0.13.0] – 2026-11-27

**Hromadné odkazy z doplňku** a volitelná **AI přes předplatné Claude**. Nainstaluje se
automaticky z 0.12.0; doplněk do Chrome je potřeba ručně aktualizovat (nové oprávnění).

### Přidáno
- Dokumentace A2: uživatelský návod, doplněk, přehled funkcí (pravidla předvýběru),
  technická dokumentace, Známá omezení (AI přes předplatné), „co zkontrolovat po dvou letech“.
- Hromadné odkazy (A2): rozbor odkazů na Fastshare pravidly – titul, série, díl, kvalita
  (4K / 1080p / 720p…), jazyk, rok a velikost; seskupení dílů a verzí filmů, předvýběr
  nejlepší verze (přednost 4K, minimum 1080p), duplicity, „už staženo / ve frontě“.
  API `POST /api/links/analyze`.
- Doplněk: **Odkazy na stránce (N)** v popupu a „Najít odkazy ke stažení na NAS…“ v menu
  stránky – sběr odkazů na Fastshare z aktivní karty (i adresy zapsané jen jako text),
  nové **okno výběru** se skupinami, štítky kvality a jazyka, doporučeným výběrem, cílem
  a tlačítkem **Stáhnout vybrané (N)**. Nové oprávnění doplňku `scripting` (jen po kliknutí).
- **Nastavení → AI a hromadné odkazy**: zapnutí AI, token předplatného Claude (z `claude setup-token`,
  uložený jen na NAS), model, minimální a preferovaná kvalita, **Ověřit AI**, platnost tokenu.
- Docker obraz obsahuje Claude Code CLI (připnutá verze, vlastní aktualizace vypnuté).
- **Zpřesnění pomocí AI** (`POST /api/links/refine`): okno výběru nejdřív ukáže výsledek pravidel,
  pak ho AI zpřesní (sjednotí názvy, pozná díly i u nepřehledných názvů) – „Seřazeno AI“.
  Claude Code běží bez nástrojů, v prázdné složce, s odpovědí podle JSON schématu; texty ze
  stránky jsou jen data, server přijme jen známá id odkazů. Při chybě/limitu zůstanou pravidla.

### Opraveno
- Docker obraz: doplněk do Chrome a changelog nebyly na NAS dostupné (chyběly `EXTENSION_DIR`
  a `CHANGELOG_FILE`). CI to nově kontroluje.

### Opraveno
- Když na PC běží starší proces serveru, který už podává nové stránky z disku, stránka to pozná
  (soubor `VERSION` vs. `/api/health`) a napíše „Server běží ve verzi X, ale stránka je ve verzi Y“
  místo matoucí chyby „Method Not Allowed“. Obecné odpovědi 404/405 se hlásí jako starší server.

## [0.12.0] – 2026-11-27

První vydání s automatickými aktualizacemi – **tuto verzi je potřeba nainstalovat ručně**
(viz návod pro Synology). Další verze už se nainstalují samy.

### Přidáno
- Kompletní dokumentace: uživatelský návod, přehled funkcí a vzorců, technická dokumentace
  s ASCII diagramy, vývoj a vydání (včetně „co zkontrolovat po dvou letech“), rozšířená
  Známá omezení, README jako rozcestník.
- CI: kontrola odkazů v dokumentaci (`scripts/check_links.py`) a sken osobních údajů
  v celé historii gitu (`check_personal_data.py --history`).
- **Automatické aktualizace**: aplikace každých 6 hodin zjistí v registru ghcr.io novější verzi,
  nainstaluje ji, až nic nestahuje (nejpozději do 24 h), přes pomocný kontejner `updater`
  (`docker:cli`, bez síťového portu). Stavový automat: nekontrolováno → kontroluji → aktuální /
  dostupná → stahuji → instaluji → aktualizováno / chyba. Ve vývojovém režimu vypnuto.
- Pruh „Je dostupná verze… / Instalovat teď“, okno **Instaluji aktualizaci…** ve všech
  otevřených prohlížečích, hláška **Aktualizováno na verzi X** s odkazem **Co je nového**.
- Nastavení → Aktualizace: přepínač, ruční kontrola, GitHub uživatel a token, stav updateru.
- `docker-compose.yml` pro Synology obsahuje službu `updater` a obraz `:latest`.
- Vydávání tagem `vX.Y.Z`: kontrola verze a changelogu, testy, Docker obraz `X.Y.Z` / `X.Y` /
  `latest` (amd64 + arm64), GitHub Release s poznámkami, zipem doplňku a `docker-compose.yml`.
- `scripts/release_tools.py` (check / notes / bump), shoda verzí serveru a doplňku v CI.
- Návod `docs/vyvoj-a-vydani.md`.
- Doplněk: **upozornění ve Windows** na dokončení a chybu (jen vlastní stahování, lze vypnout),
  **odznak** s počtem aktivních stahování na ikoně, klik na upozornění otevře aplikaci.
- Doplněk hlásí **novou verzi doplňku** na serveru a nabídne její stažení.
- Server nabízí zip doplňku (`GET /api/extension/download`), Nastavení → Doplněk do Chrome.
- **Doplněk do Chrome** (Manifest V3): nastavení (adresa serveru, klíč, jméno, test spojení,
  oprávnění jen pro zadaný server), kontextové menu **Stáhnout na NAS** a **Stáhnout na NAS do…**,
  **Stáhnout tuto stránku**, popup s vložením odkazů, výběrem cíle a přehledem fronty.
- Návod `docs/doplnek-chrome.md`, jednotkové testy doplňku v CI (`npm test`).
- Obrazovka **Historie**: hotová, neúspěšná a zrušená stahování, hledání v názvu i odkazu,
  filtr podle uživatele a stavu, stránkování, Do PC, Znovu stáhnout, Odebrat záznam.
- Fronta skrývá hotová a zrušená stahování starší než 24 hodin (zůstávají v Historii);
  chyby zůstávají ve Frontě, dokud je někdo nevyřeší.
- **Fastshare** (premium): přihlášení e-mailem a heslem, pamatování session, obnovení
  přihlášení po vypršení, převod odkazu na přímé stažení, původní název souboru,
  srozumitelné chyby (špatné heslo, nedostatek kreditu, smazaný soubor, údržba).
- Nastavení → Fastshare: uložení účtu (heslo jen v `/config/secrets.json` s právy 0600,
  API ho nikdy nevrací), ověření účtu se zobrazením kreditu a platnosti.
- Dokument **Známá omezení** (`docs/znama-omezeni.md`).
- Přístupový klíč domácnosti: nastavení při prvním spuštění, přihlášení klíčem a jménem,
  podepsaná cookie (HttpOnly, SameSite=Lax), ochrana proti hádání klíče.
- Celé API kromě `/api/health` a `/api/auth/*` vyžaduje přihlášení; doplněk může
  používat `Authorization: Bearer <klíč>` a jméno v `X-User-Name`.
- Menu uživatele (změna jména, odhlášení), filtr **Jen moje** ve Frontě,
  jméno u každého stahování bere server z přihlášení.
- Změna klíče v Nastavení → Přístup odhlásí všechna ostatní zařízení.
- `python -m downloader.reset_key` pro případ zapomenutého klíče.
- Cíle uložení: pojmenované složky v `/data`, výchozí cíl, výběr cíle při přidání,
  správa v nové stránce **Nastavení** (přidat / upravit / nastavit výchozí / smazat).
- Při prvním spuštění se cíle založí automaticky podle složek připojených do `/data`.
- Značka `.nas-downloader` v každém cíli – odpojená složka PC se hlásí jako nedostupná
  a nic se do ní neuloží.
- Tlačítko **Do tohoto PC** u hotové položky (`GET /api/downloads/{id}/file`).
- Nastavení počtu souběžných stahování (uloženo v databázi, platí okamžitě).
- Databáze: migrace na verzi 2 (tabulky `targets`, `settings`).
- CI kontroluje i skripty webového rozhraní ESLintem.
- Obrazovka Fronta podle mockupu: stav, název, hosting a cíl u každé položky; tlačítka
  Pozastavit / Pokračovat / Zrušit / Zkusit znovu / Odebrat; „Pozastavit vše“ a „Spustit vše“;
  celková rychlost; Ctrl+Enter v poli odkazů spustí stahování.
- Živý průběh přes Server-Sent Events (`/api/events`), záložně dotazování.
- API akcí: `POST /api/downloads/{id}/pause|resume|cancel|retry`, `DELETE /api/downloads/{id}`,
  `POST /api/downloads/pause-all|resume-all`.
- Pauza zachová rozstahovanou část, zrušení ji smaže, odebrání hotové položky soubor ponechá.
- Jádro stahování přímých odkazů: fronta v SQLite (`/config/downloader.db`), správce stahování
  s limitem souběžnosti (`MAX_CONCURRENT`, výchozí 3), navazováním přes HTTP Range,
  opakováním s rostoucí pauzou (`MAX_ATTEMPTS`, výchozí 5) a kontrolou volného místa.
- Rozpracovaná stahování se ukládají jako skryté `.nasdl-<id>.part` a po restartu navážou.
- Název souboru z `Content-Disposition` nebo z adresy, kolize → `název (2).ext`.
- API `GET/POST /api/downloads` a jednoduchá fronta ve webovém rozhraní (obnova každou sekundu).
- Dočasně: soubory se ukládají do první podsložky `/data` (cíle přijdou v přírůstku 4).
- Webový server (FastAPI) s kontrolou stavu `/api/health` a úvodní stránkou „Stav serveru“.
- Docker obraz se spouštěním pod uživatelem `PUID`/`PGID`, kontrolou zdraví a projekt pro Synology.
- CI publikuje testovací obraz `ghcr.io/…/nas-downloader:dev` (amd64 + arm64) po smoke testu.
- Návod na instalaci na Synology.
- Spouštěč `Spustit-Downloader.cmd` pro lokální spuštění na Windows dvojklikem.
- Kostra projektu, dokumentace rozsahu, metaplán, implementační plán a mockupy.
- CI: lint (ruff, eslint), typy (mypy), testy (pytest), build Docker obrazu,
  kontrola osobních a tajných údajů (vlastní skener + Gitleaks).
