# Uživatelský návod

NAS Downloader stahuje soubory z **Fastshare** a z **přímých odkazů** na NAS v domácí síti.
Stahování běží na NAS, takže počítač můžeš klidně vypnout.

Instalaci na NAS popisuje [Instalace na Synology](instalace-synology.md),
doplněk do prohlížeče [Doplněk do Chrome](doplnek-chrome.md).

## Přihlášení

Otevři v prohlížeči adresu aplikace (např. `http://nazev-nas.local:8080`).

- **Poprvé** (jen jednou za celou domácnost): nastav přístupový klíč a své jméno.
- **Další členové domácnosti**: zadají společný klíč a **své** jméno. Jméno se zobrazuje
  u stahování, aby bylo vidět, kdo co stahuje.
- Prohlížeč si přihlášení pamatuje. Jméno změníš nebo se odhlásíš dole v levém menu (klik na
  své jméno).

## Menu

Vlevo je menu **Fronta** (číslo u ní = kolik stahování ještě neskončilo), **Historie**
a **Nastavení** – to se po otevření rozbalí na podstránky. Na telefonu se menu schová pod
tlačítko **☰** vlevo nahoře.

## Fronta – stahování

1. Do pole **Přidat stahování** vlož jeden nebo více odkazů (každý na nový řádek).
2. Vyber **Uložit do** (cíl, např. *NAS – Stažené*).
3. **Stáhnout** (nebo Ctrl+Enter).

Každá položka ukazuje stav, průběh, rychlost a zbývající čas. Tlačítka:

| Stav | Co můžeš udělat |
|---|---|
| Stahuje se / Ve frontě | ⏸ pozastavit, ✕ zrušit (rozstahovaná část se smaže) |
| Pozastaveno | ▶ pokračovat (naváže, kde skončilo), ✕ zrušit |
| Chyba / Zrušeno | ↻ zkusit znovu, 🗑 odebrat ze seznamu |
| Hotovo | **Do tohoto PC** (stáhne soubor z NAS do počítače), 🗑 odebrat ze seznamu |

- **Pozastavit vše / Spustit vše** – např. když potřebuješ plnou rychlost internetu.
- **Jen moje** – ukáže jen tvoje stahování.
- Najednou se stahují nejvýš 3 soubory (změníš v Nastavení), ostatní čekají ve frontě.
- Při výpadku internetu nebo restartu NAS se stahování samo obnoví a naváže.
- Hotová a zrušená stahování zmizí z Fronty po 24 hodinách – najdeš je v **Historii**.

## Hromadné odkazy z doplňku

Na stránce s mnoha odkazy na Fastshare (fórum, seznam dílů seriálu…) klikni na ikonu doplňku →
**Odkazy na stránce (N)**, nebo pravým tlačítkem na stránku → **Najít odkazy ke stažení na NAS…**.

Otevře se **okno výběru**:

- odkazy jsou seskupené – seriál po sériích a dílech, filmy po verzích;
- u každého je kvalita (4K / 1080p / 720p…), **zvuk** (stereo / prostorový 5.1…), jazyk
  (CZ, dabing, titulky) a velikost; když na Fastshare někdo soubor ohodnotil nebo okomentoval,
  uvidíš i **hodnocení** a **počet komentářů**;
- šipka **↗** na konci řádku otevře stránku souboru na Fastshare (komentáře, popis) v nové
  kartě; po najetí myší na řádek se ukážou technické údaje (délka, kodeky, počet kanálů);
- **předvybraná** je nejlepší verze každého dílu: přednostně **4K**, jinak **1080p**;
  při stejné úrovni kvality má přednost verze s **prostorovým zvukem** (5.1, 7.1, DTS…);
  kvalitu pozná i z **rozlišení v náhledu** (např. „1440x1080“), když není v názvu;
  verze pod 1080p, duplicity a soubory, které už máš staženo nebo ve frontě, předvybrané nejsou;
- **Doporučený výběr** / **Zrušit výběr**, zaškrtnutím skupiny vybereš celý seriál;
- vyber **cíl** a **Stáhnout vybrané (N)**. Nic se nestáhne samo.

Hned po otevření si okno ze stránek jednotlivých souborů načte **skutečné rozlišení a zvuk**
(„Načítám zvuk a podrobnosti…“, u desítek odkazů pár sekund) a podle nich předvýběr přepočítá.
Fastshare vlastní „hvězdičkové“ hodnocení nemá – zobrazí se jen palce nahoru/dolů, pokud je
stránka souboru ukazuje.

Když je zapnutá **AI**, okno nejdřív ukáže seřazení podle pravidel a za pár sekund ho zpřesní
(„Seřazeno AI“) – pozná díly i u nepřehledných názvů a sjednotí názvy. Výběr, který mezitím
ručně upravíš, AI nepřepíše.

## Historie

Všechna dokončená, neúspěšná a zrušená stahování. Hledání podle názvu nebo odkazu, filtr podle
uživatele a stavu. **Znovu stáhnout** přidá odkaz znovu do fronty, **Odebrat záznam** smaže jen
řádek v historii – soubor na NAS zůstane.

## Nastavení

| Podstránka | K čemu |
|---|---|
| Stahování | počet souběžných stahování; cíle uložení – kam se ukládá, výchozí cíl, složka z jiného PC (viz návod pro Synology) |
| Fastshare | e-mail a heslo k premium účtu, zbývající kredit |
| AI a hromadné odkazy | zapnutí AI, token předplatného Claude, model, minimální a preferovaná kvalita, prostorový zvuk |
| Vzhled | vzhled aplikace a volba Podle systému (viz níže) |
| Přístup a doplněk | změna přístupového klíče (ostatní se pak přihlásí znovu); stažení doplňku do Chrome |
| Aktualizace | automatické aktualizace, ruční kontrola, GitHub token (jen pro soukromý obraz) |

### Vzhled

Na výběr jsou **Světlý** (původní), **Tmavý**, **Sklo** (průsvitné matné panely nad jemným
barevným pozadím) a **Tmavé sklo**. Změna se projeví hned a platí jen v tom prohlížeči, kde ji
uděláš – každý v domácnosti si zvolí svůj.

**Podle systému** (výchozí zapnuto): když má Windows nebo telefon tmavý režim, Světlý se
přepne na Tmavý a Sklo na Tmavé sklo. Kdo chce mít vzhled pořád stejný, přepínač vypne.

## Fastshare

- Funguje s **premium účtem** (kreditem). Zadej ho v Nastavení → Fastshare → **Uložit a ověřit**.
- Odkaz z Fastshare vlož do Fronty jako jakýkoli jiný (`https://fastshare.cloud/…`; starší adresy `fastshare.cz` fungují taky).
- Typické hlášky: *Nedostatek kreditu* (dobij kredit a **Zkusit znovu**), *Soubor byl smazán*,
  *Přihlášení selhalo* (zkontroluj heslo v Nastavení).

## AI (volitelné)

AI používá tvé **měsíční předplatné Claude** (ne placené API):

1. Na PC nainstaluj Claude Code a přihlas se předplatným.
2. V PowerShellu spusť `claude setup-token`, v prohlížeči potvrď a zkopíruj vypsaný token.
3. **Nastavení → AI a hromadné odkazy**: vlož token, **Uložit**, zapni **Zpřesňovat pomocí AI**
   a klikni na **Ověřit AI** (má odpovědět „AI funguje“).

Token platí 1 rok – Nastavení upozorní měsíc předem. AI čerpá limity předplatného; když dojdou,
okno výběru funguje dál podle pravidel. Jen pro osobní použití v domácnosti.

## Aktualizace

Aplikace se aktualizuje sama. Když je k dispozici nová verze, nahoře se ukáže modrý pruh –
nainstaluje se, až nic nestahuje, nebo hned tlačítkem **Instalovat teď**. Během instalace se
ukáže okno *Instaluji aktualizaci…* a stránka se sama obnoví. Pak uvidíš **Aktualizováno na
verzi X** a v **Co je nového** seznam změn.

## Když něco nejde

| Hláška | Co dělat |
|---|---|
| Server neodpovídá | Je NAS zapnutý? Běží kontejner v Container Manageru? |
| Cíl … není připojená | PC se sdílenou složkou je vypnuté – zapni ho a **Zkusit znovu**. |
| Na cílovém disku není dost místa | Uvolni místo nebo zvol jiný cíl. |
| Soubor nebyl nalezen (HTTP 404) | Odkaz už neplatí. |
| Nesprávný přístupový klíč | Klíč se mohl změnit – zeptej se toho, kdo ho spravuje. |

Další omezení: [Známá omezení](znama-omezeni.md).
