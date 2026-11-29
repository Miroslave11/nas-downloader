# Rozsah V1 (odsouhlaseno 2026-11-27)

Aplikace pro stahování souborů z internetu (hlavně Fastshare) běžící trvale na NAS
(Synology), ovládaná z ostatních počítačů v domácí síti přes webové rozhraní
a doplněk do Chrome.

## V1 musí umět

1. **Server na Synology v Dockeru** (Container Manager), běží trvale, fronta přežije restart.
2. **Webové rozhraní v domácí síti** – vložení jedné nebo více adres, fronta (průběh,
   rychlost, zbývající čas), pauza / pokračovat / zrušit / zkusit znovu / odebrat, historie.
3. **Fastshare s premium účtem** – přihlášení (údaje uložené jen na NAS), stažení
   s původním názvem souboru.
4. **Přímé http/https odkazy.**
5. **Spolehlivost** – navázání přerušeného stahování, automatické opakování.
6. **Cíle uložení** – složky na NAS, připojené sdílené složky PC, tlačítko
   „Stáhnout do tohoto PC“ u dokončené položky.
7. **Nastavení** – počet souběžných stahování, cíle, účet Fastshare, automatické aktualizace.
8. **Doplněk do Chrome** – pravé tlačítko „Stáhnout na NAS“, ikona v liště, nastavení
   adresy serveru / klíče / jména, upozornění na přidání a dokončení.
9. **Více uživatelů** – společný přístupový klíč domácnosti, jméno u každého stahování,
   filtr „jen moje“.
10. **Automatické aktualizace** přes GitHub Releases a Docker obraz – stavový automat,
    přepínač v Nastavení, ruční kontrola, pruh „Instaluji…“, hláška po aktualizaci,
    vypnuto ve vývoji.
11. **Kompletní dokumentace** – README (rozcestník), uživatelský návod, přehled funkcí,
    technická dokumentace s ASCII diagramy, vývoj a vydání (včetně „co zkontrolovat
    po dvou letech“), CHANGELOG, kapitola „Známá omezení“.

## Záměrně mimo rozsah V1

- Další úložiště (Uloz.to, Mega, …) – architektura je připravená na pluginy.
- Torrenty, videa, streamy.
- Automatické řešení CAPTCHA.
- Přístup z internetu, HTTPS, plnohodnotné uživatelské účty s hesly a právy.
- Plánování stahování, omezení rychlosti.
- Rozbalování archivů.
- Firefox, mobilní aplikace, Chrome Web Store.
- Samoaktualizace doplňku do Chrome (jen upozornění na novou verzi).

## Známá omezení vyplývající z rozsahu

- Soukromé repo → NAS potřebuje jednou zadaný GitHub token jen pro čtení balíčků.
- První verze se instaluje ručně; automatickou aktualizaci lze ověřit až mezi dvěma
  po sobě jdoucími vydáními.
- Doplněk do Chrome se neaktualizuje sám (omezení Chrome pro ručně instalované doplňky).
- Uložení do sdílené složky PC funguje jen při zapnutém PC.
- Změní-li Fastshare svůj web, může přestat fungovat jeho plugin, dokud se neupraví.
- Aplikace je určena ke stahování obsahu, ke kterému má uživatel práva, v souladu
  s podmínkami Fastshare.
