# NAS Downloader

Stahování souborů z **Fastshare** (premium) a z **přímých odkazů** na **Synology NAS**.
Server běží trvale na NAS, ovládá se z ostatních počítačů v domácí síti přes webové rozhraní
a doplněk do Chrome. Aktualizuje se sám z GitHub Releases (veřejný obraz, bez tokenu). Volitelně umí z doplňku hromadně
vybrat odkazy na stránce a zpřesnit je pomocí AI (Claude přes měsíční předplatné).

```
 PC: prohlížeč / doplněk Chrome ──► NAS: nas-downloader (fronta, stahování) ──► internet
                                       └─ updater ◄── GitHub Releases + ghcr.io
```

## Rozcestník

| Pro koho | Dokument | Obsah |
|---|---|---|
| Uživatel | [Uživatelský návod](docs/uzivatelsky-navod.md) | Fronta, Historie, Nastavení, Fastshare, aktualizace |
| Uživatel | [Doplněk do Chrome](docs/doplnek-chrome.md) | Instalace a používání doplňku |
| Správce NAS | [Instalace na Synology](docs/instalace-synology.md) | Nasazení, cíle, složka z PC, automatické aktualizace, řešení potíží |
| Všichni | [Přehled funkcí a vzorců](docs/prehled-funkci.md) | Co aplikace umí a jak počítá průběh, rychlost, opakování… |
| Všichni | [Známá omezení](docs/znama-omezeni.md) | Co aplikace neumí a na co si dát pozor |
| Vývojář | [Technická dokumentace](docs/technicka-dokumentace.md) | Architektura, moduly, datový model, stavové automaty, API |
| Vývojář | [Vývoj a vydání](docs/vyvoj-a-vydani.md) | Prostředí, testy, vydání, soukromí, co zkontrolovat po dvou letech |
| Všichni | [CHANGELOG](CHANGELOG.md) | Změny mezi verzemi |

Návrhové dokumenty: [rozsah V1](docs/rozsah-v1.md) · [metaplán](docs/metaplan.md) ·
[implementační plán](docs/implementacni-plan.md) · [mockupy](docs/mockupy.md) ·
V2/A2 hromadné odkazy: [rozsah](docs/v2/a2-rozsah.md) · [metaplán](docs/v2/a2-metaplan.md) ·
[implementační plán](docs/v2/a2-implementacni-plan.md)

## Rychlý start pro vývoj (Windows)

Dvojklik na `Spustit-Downloader.cmd` – připraví prostředí, spustí server na
`http://127.0.0.1:8080` a otevře prohlížeč. Podrobnosti v [Vývoj a vydání](docs/vyvoj-a-vydani.md).

## Důležitá upozornění

- **Jen pro legální obsah.** Aplikace je nástroj pro stahování souborů, ke kterým máš právo
  (vlastní soubory, volná díla, obsah, jehož stažení dovoluje zákon nebo licence). Za to, co
  si kdo stáhne, odpovídá on sám, ne autor aplikace.
- **Vlastní účty.** Fastshare se používá s tvým vlastním premium účtem podle jeho podmínek.
  Aplikace neobchází žádnou ochranu ani placení.
- **AI přes předplatné Claude je jen pro osobní použití.** Každý zadává svůj vlastní token
  z `claude setup-token`. Token nesdílej a aplikaci s ním neprovozuj jako službu pro jiné lidi –
  na to slouží placené API Anthropicu. Řiď se aktuálními podmínkami Anthropicu.
- **Jen do domácí sítě.** Server nevystavuj do internetu (žádné přesměrování portu, žádný
  reverzní proxy ven). Ochranou je jen společný klíč domácnosti a provoz po HTTP bez šifrování.
- **Updater má přístup k Dockeru na NAS** (`/var/run/docker.sock`), aby mohl aplikaci
  aktualizovat. Nemá síťový port a dělá jen tuto jednu věc – ale instaluj jen obraz, kterému věříš.

## Licence

Bez licence – **všechna práva vyhrazena**. Kód je veřejně k nahlédnutí a obraz aplikace ke
stažení pro vlastní použití, ale bez výslovného svolení autora ho nelze dál šířit ani upravovat
a šířit upravené verze. Software je poskytován „tak, jak je“, bez jakékoli záruky; autor
neodpovídá za škody ani za způsob, jakým ho kdo použije.

## Osobní data

Do repozitáře nepatří skutečné e-maily, hesla, tokeny, IP adresy, cesty k vlastním složkám ani
exporty z prohlížeče. Všechny ukázky jsou vymyšlené (`uzivatel@example.com`,
`http://nazev-nas.local:8080`). CI kontroluje soubory i celou historii.
