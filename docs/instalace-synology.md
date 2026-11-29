# Instalace na Synology NAS

Návod pro DSM 7.2 a novější s balíčkem **Container Manager**.
Všechny názvy, cesty a účty v návodu jsou ukázkové – nahraď je svými.

```
 PC (prohlížeč) ──HTTP :8080──►  Synology NAS
                                 └─ Container Manager
                                    └─ projekt „nas-downloader“
                                       ├─ /config  ◄── /volume1/docker/nas-downloader/config
                                       └─ /data/…  ◄── tvoje sdílené složky
```

## 1. Co budeš potřebovat

- Synology s DSM 7.2+ a nainstalovaným **Container Manager** (Centrum balíčků).
- 10 minut času. Žádný účet na GitHubu ani SSH nejsou potřeba – obraz aplikace
  `ghcr.io/miroslave11/nas-downloader` je veřejný.

## 2. Číslo uživatele (PUID a PGID)

Aplikace běží pod tvým uživatelem DSM, aby mohla zapisovat do tvých sdílených složek.
V compose se zadává jeho číslo:

- **PGID = 100** (skupina *users*) platí skoro vždy.
- **PUID**: první uživatel vytvořený na NAS má obvykle **1026**, další 1027, 1028…
  Když si nejsi jistý, nech 1026. Kdyby aplikace po spuštění ukázala červený řádek
  „nelze zapisovat“, zjisti přesné číslo podle kroku 3.

## 3. Přesné číslo uživatele přes SSH (jen když je potřeba)

1. DSM → **Ovládací panel** → **Terminál a SNMP** → zaškrtni **Povolit službu SSH** → Použít.
2. Na PC v PowerShellu: `ssh tvuj-uzivatel@nazev-nas.local` a na NAS příkaz `id`.
   Výsledek `uid=1026(tvuj-uzivatel) gid=100(users) …` → **PUID = 1026, PGID = 100**.
3. `exit` a SSH v Ovládacím panelu zase vypni.

## 4. Složky

V **File Station**:

1. Ve sdílené složce `docker` vytvoř složku `nas-downloader` a v ní `config`.
   (Sdílená složka `docker` vzniká s instalací Container Manageru.)
2. Sdílenou složku pro stažené soubory (např. `Stazene`) použij existující nebo ji vytvoř
   v **Ovládací panel → Sdílená složka**. Tvůj uživatel do ní musí mít právo zápisu.

## 5. Projekt v Container Manageru

1. **Container Manager** → **Projekt** → **Vytvořit**.
2. Název projektu: `nas-downloader`.
3. Cesta: `/docker/nas-downloader`.
4. Zdroj: **Vytvořit docker-compose.yml** a vlož obsah souboru
   [`deploy/synology/docker-compose.yml`](../deploy/synology/docker-compose.yml)
   (je i u každého GitHub Release). Obsahuje dvě služby: aplikaci a pomocný `updater`.
5. Uprav řádky označené `# <-- UPRAV`:
   - `PUID` a `PGID` podle kroku 2,
   - cestu k sdílené složce (`/volume1/Stazene` → tvoje složka).
6. **Další** → (webový portál nenastavuj) → **Hotovo**. Container Manager stáhne obraz a spustí ho.

## 6. První spuštění

Na libovolném PC v síti otevři `http://nazev-nas.local:8080` (nebo IP adresu NAS).

1. Nastav **přístupový klíč domácnosti** (aspoň 6 znaků) a své jméno. Klíč pak dej ostatním
   v domácnosti – každý se přihlásí klíčem a svým jménem. Prohlížeč si přihlášení pamatuje.
2. **Nastavení → Stahování → Cíle uložení**: zkontroluj, že je tu tvoje složka (např. *Stazene*) jako výchozí.
3. **Nastavení → Fastshare**: zadej e-mail a heslo k premium účtu a **Uložit a ověřit** –
   ukáže se zbývající kredit.
4. **Nastavení → Aktualizace**: zkontroluj, že jsou automatické aktualizace zapnuté a pole
   „Pomocný kontejner“ ukazuje **běží**. GitHub uživatele a token nech prázdné (veřejný obraz).
5. Nainstaluj si doplněk do Chrome – viz [Doplněk do Chrome](doplnek-chrome.md).
6. *Volitelně* **Nastavení → AI a hromadné odkazy**: token z `claude setup-token` (na PC),
   zapnout a **Ověřit AI** – viz [uživatelský návod](uzivatelsky-navod.md#ai-volitelné).

Klíč jde změnit v **Nastavení → Přístup a doplněk** (ostatní se pak musí přihlásit znovu).
Zapomenutý klíč – viz tabulka „Když něco nejde“ (databázi nemaž, přišel bys o frontu a cíle).

## 7. Další cílové složky (volitelné)

Aplikace vidí jen složky, které jsou v `docker-compose.yml` připojené pod `/data/…`.
Při prvním spuštění sama založí cíl pro každou takovou složku. Další přidáš takto:

1. Do `volumes` přidej řádek, např. `- /volume1/Filmy:/data/filmy`, a projekt **sestav znovu**.
2. V aplikaci **Nastavení → Stahování → Přidat cíl**: název `NAS – Filmy`, složka `filmy`.

### Složka na jiném počítači

1. Na PC nasdílej složku (Vlastnosti → Sdílení) a zapamatuj si její síťovou adresu.
2. V DSM vytvoř prázdnou složku `/docker/nas-downloader/pc-kancelar`.
3. **File Station → Nástroje → Připojit vzdálenou složku → Sdílená složka CIFS**: zadej síťovou
   adresu složky PC, účet PC a jako přípojný bod zvol `/docker/nas-downloader/pc-kancelar`.
4. V compose odkomentuj řádek `- ./pc-kancelar:/data/pc-kancelar` a projekt sestav znovu.
5. V aplikaci přidej cíl se složkou `pc-kancelar`.

Každý cíl obsahuje skrytý soubor `.nas-downloader`. Když je PC vypnuté a složka odpojená,
aplikace značku nenajde, cíl ukáže jako **Nedostupné** a nic do něj neuloží – soubory tak
neskončí omylem na disku NAS. Po zapnutí PC a opětovném připojení složky stačí stahování
**Zkusit znovu** (pokud složka zůstane bez značky, otevři cíl v Nastavení a ulož ho).

## 8. Automatické aktualizace

```
 GitHub Release ─► obraz ghcr.io/…:latest
                         ▲
 aplikace (každých 6 h): je v registru novější verze? ──► updater: docker pull + restart aplikace
```

- Zapínají se v **Nastavení → Aktualizace** (výchozí stav: zapnuto). Nová verze se nainstaluje,
  až nic nestahuje (nejpozději do 24 hodin – rozpracovaná stahování po restartu navážou).
  Hned ji nainstaluješ tlačítkem **Instalovat teď** v modrém pruhu nebo **Zkontrolovat nyní**.
- Během instalace se ve všech otevřených prohlížečích ukáže okno **Instaluji aktualizaci…**,
  stránka se po restartu sama obnoví a nahoře se objeví **Aktualizováno na verzi X**
  s odkazem **Co je nového**.
- Podmínky: v compose je obraz `:latest` a běží kontejner `nas-downloader-updater`.

**Důležité:**

- **První verzi s updaterem instaluješ ručně** (projekt podle tohoto návodu). Automatická
  aktualizace funguje až od ní dál – vyzkoušet ji jde vždy jen mezi **dvěma po sobě jdoucími
  vydáními** (např. 0.12.0 → 1.0.0).
- Updater má přístup k Dockeru na NAS (`/var/run/docker.sock`) – může spouštět a měnit
  kontejnery. Proto nemá žádný síťový port a dělá jen jednu věc: aktualizuje kontejner
  `nas-downloader`.

### Ruční aktualizace (záložní postup)

Přes SSH (zapnutí SSH viz krok 3):

```sh
cd /volume1/docker/nas-downloader
sudo docker compose pull
sudo docker compose up -d
```

Bez SSH: Container Manager → **Projekt** → `nas-downloader` → **Zastavit**,
**Obraz** → obraz `nas-downloader` **Odstranit**, **Projekt** → **Sestavit**.
Verzi poznáš vpravo nahoře na stránce.

## Když něco nejde

| Příznak | Řešení |
|---|---|
| Projekt se nespustí, chyba `unauthorized` / `denied` | Obraz není veřejný (jde o soukromou kopii projektu) – viz [Soukromý obraz](#soukromý-obraz-vlastní-kopie-projektu). |
| Stránka se nenačte | Kontejner běží? (Container Manager → Kontejner). Je zapnutý firewall DSM? Povol port 8080 pro domácí síť. |
| Port 8080 je obsazený | V compose změň `"8080:8080"` na např. `"8081:8080"` a otevírej `:8081`. |
| Červený řádek „nelze zapisovat“ | PUID/PGID neodpovídá uživateli, který má do složky právo zápisu – oprav v compose a projekt sestav znovu. |
| Zapomenutý přístupový klíč | Přes SSH: `cd /volume1/docker/nas-downloader && sudo docker compose exec downloader python -m downloader.reset_key` – smaže klíč; při dalším otevření aplikace nastavíš nový. Fronta i cíle zůstanou. |
| Aktualizace: „Pomocný kontejner updater neběží“ | V Container Manageru zkontroluj kontejner `nas-downloader-updater`; v compose musí být služba `updater` (viz `deploy/synology/docker-compose.yml`). |
| Aktualizace: „GitHub token byl odmítnut“ | Zadaný token vypršel nebo nemá `read:packages`. U veřejného obrazu pole uživatel a token v Nastavení → Aktualizace vymaž a ulož; u soukromé kopie vytvoř nový token. |
| Aktualizace: „běží verze X místo Y“ | V compose není obraz `:latest` – oprav řádek `image:` a projekt sestav znovu. |
| Kontejner se po restartu NAS nespustí | V compose musí být `restart: unless-stopped`. Container Manager musí startovat s DSM (výchozí). |

## Soukromý obraz (vlastní kopie projektu)

Jen pro případ, že si projekt zkopíruješ do vlastního **soukromého** repozitáře a obraz
`ghcr.io/<tvuj-ucet>/nas-downloader` zůstane soukromý. Pak se NAS musí do registru přihlásit:

1. GitHub → **Settings → Developer settings → Personal access tokens → Tokens (classic)** →
   nový token jen s `read:packages`, platnost 1 rok.
2. Přes SSH (krok 3) na NAS: `sudo docker login ghcr.io -u tvuj-github-ucet` a jako heslo vlož token.
3. V aplikaci **Nastavení → Aktualizace** zadej GitHub uživatele a stejný token a **Uložit**.
