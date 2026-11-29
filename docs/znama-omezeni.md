# Známá omezení

Průběžně doplňovaný seznam věcí, které aplikace záměrně nebo zatím neumí.

## Fastshare

- Fastshare nemá veřejné API. Plugin čte web stejně jako prohlížeč
  (přihlášení `POST /sql.php`, profil `/user`, odkaz `…/download.php?id=…` na stránce souboru).
  **Když Fastshare změní vzhled webu, stahování z Fastshare přestane fungovat**, dokud se
  plugin neupraví (`src/downloader/hosts/fastshare.py`). Chyba pak zní
  „Na stránce Fastshare jsem nenašel odkaz ke stažení“.
- Podporováno je jen stahování **s premium účtem (kreditem)**. Stahování zdarma
  (pomalé, s CAPTCHA) aplikace neumí a CAPTCHA záměrně neobchází.
- Přihlášení přes „odkaz z e-mailu“ (magic link) aplikace nepoužívá – potřebuje e-mail a heslo.
- Web Fastshare je za Cloudflare. Pokud by Cloudflare začal požadavky aplikace blokovat,
  projeví se to chybou přihlášení.

## Cíle uložení

- Složka z jiného PC funguje jen tehdy, když je PC zapnuté a složka připojená v DSM.
  Odpojenou složku aplikace pozná podle chybějící značky `.nas-downloader`.
- Aplikace vidí jen složky připojené do kontejneru pod `/data` – nový cíl mimo ně
  vyžaduje úpravu `docker-compose.yml` a nové sestavení projektu.

## Přístup

- Jeden společný klíč pro celou domácnost, bez rozlišení práv – kdo zná klíč,
  vidí a ovládá všechna stahování.
- Spojení v domácí síti je HTTP (bez šifrování). Aplikace není určená k vystavení do internetu.

## Aktualizace

- Obraz `ghcr.io/miroslave11/nas-downloader` je veřejný – NAS ho stahuje i aktualizuje bez
  přihlášení. GitHub token je potřeba jen pro vlastní soukromou kopii projektu
  (viz [instalace](instalace-synology.md#soukromý-obraz-vlastní-kopie-projektu)).
- **První verzi s updaterem je nutné nainstalovat ručně.** Automatickou aktualizaci lze ověřit
  jen mezi **dvěma po sobě jdoucími vydáními**.
- Aplikace je **nepodepsaná** – důvěra stojí na tom, že obraz pochází z registru ghcr.io
  účtu autora a sestavuje ho veřejně viditelný workflow GitHub Actions z tohoto repozitáře.
- Pomocný kontejner `updater` má přístup k Dockeru na NAS (`docker.sock`). Nemá síťový port
  a provádí jen aktualizaci kontejneru `nas-downloader`, ale jde o silné oprávnění.
- Aktualizace se nainstaluje, až nic nestahuje, nejpozději ale do 24 hodin – rozpracovaná
  stahování se pak přeruší a po restartu navážou (u serverů bez podpory Range od začátku).
- Ve vývojovém režimu (`APP_ENV=dev`, spouštěč na PC) jsou aktualizace vypnuté.

## AI a hromadné odkazy

- AI používá **měsíční předplatné Claude** přes Claude Code (`claude -p`) s tokenem z
  `claude setup-token`. To je povolené pro **osobní použití** – aplikaci pro jiné lidi by bylo
  nutné přepnout na placené API.
- Čerpá limity předplatného (sdílené s běžným používáním Claude). Po vyčerpání okno výběru
  funguje dál jen podle pravidel.
- Zpřesnění trvá obvykle 5–15 s; najednou se AI posílá nejvýš 200 odkazů.
- Token platí 1 rok, pak je potřeba vytvořit nový.
- AI vidí jen název stránky a texty/názvy odkazů. Texty z cizích stránek mohou obsahovat
  podvržené „pokyny“ – AI proto běží bez nástrojů a může jen navrhnout předvýběr, nic nestahuje.
- Rozpoznávání podle pravidel je heuristika – u neobvyklých názvů může díl nebo kvalitu minout.
- Zvuk a přesné rozlišení se čtou ze stránek jednotlivých souborů na Fastshare (nejvýš 200 na
  okno). Když stránka údaj nemá nebo se nenačte, zůstane odhad z názvu a náhledu.
- Fastshare nemá hodnocení hvězdičkami ani napojení na filmové databáze – okno ukáže jen palce
  a počet komentářů, pokud je stránka souboru zobrazuje. Když Fastshare změní vzhled stránky,
  podrobnosti se přestanou načítat (stahování to neovlivní); oprava je v `links/details.py`.
- Zápis „Název - 04 - …“ bez čísla série se řadí do 1. série.
- Hromadné odkazy umí jen Fastshare a jen aktuální stránku (ne stránkování fóra).
- Docker obraz je kvůli Claude Code větší (zhruba o 200 MB).

## Doplněk do Chrome

- Instaluje se ručně v režimu pro vývojáře (není v Chrome Web Store) a **sám se neaktualizuje** –
  jen upozorní na novou verzi; novou verzi je třeba rozbalit do stejné složky a dát ↻.
- Chrome může při spuštění upozorňovat na doplňky v režimu pro vývojáře – je to v pořádku.
- Antivirus nebo firemní zásady Chrome mohou ručně nahrané doplňky blokovat.
- Upozornění kontroluje každých 30 s, takže se mohou zpozdit až o půl minuty.
- Firefox ani mobilní prohlížeče podporované nejsou.

## Stahování

- Servery bez podpory HTTP Range neumí navázat – po přerušení se stahuje od začátku.
- Torrenty, videa ze streamovacích webů a další úložiště (Uloz.to, Mega, …) nejsou podporované.
- Rychlost se neomezuje a stahování nejde naplánovat na noc.
