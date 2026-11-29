# Mockupy obrazovek V1 (návrh)

Všechna jména, odkazy a složky jsou vymyšlené.

## 1. Přihlášení

První spuštění (jen jednou – nastaví správce domácnosti):

```
┌──────────────────────────────────────────────┐
│              ⬇  Downloader                   │
│                                              │
│   Vítej! Nastav přístupový klíč domácnosti.  │
│                                              │
│   Přístupový klíč   [••••••••••••      ]     │
│   Znovu             [••••••••••••      ]     │
│                                              │
│                         [ Uložit a pokračovat ]
└──────────────────────────────────────────────┘
```

Běžné přihlášení (každý prohlížeč si ho pamatuje):

```
┌──────────────────────────────────────────────┐
│              ⬇  Downloader                   │
│                                              │
│   Přístupový klíč   [••••••••••••      ]     │
│   Tvoje jméno       [Petr              ]     │
│                                              │
│                                 [ Vstoupit ] │
└──────────────────────────────────────────────┘
```

## 2. Fronta (hlavní obrazovka)

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ ⬇ Downloader      [ Fronta ]  Historie   Nastavení           Petr ▾  v1.0.0 │
├──────────────────────────────────────────────────────────────────────────────┤
│ ℹ Je dostupná verze 1.1.0 – nainstaluje se, až nic nebude stahovat. [Teď]   │
├──────────────────────────────────────────────────────────────────────────────┤
│ Vlož odkazy (každý na nový řádek):                                           │
│ ┌──────────────────────────────────────────────────────────────────────────┐ │
│ │ https://fastshare.cz/1234567/ukazka-dovolena.zip                         │ │
│ │ https://example.com/soubory/navod.pdf                                    │ │
│ └──────────────────────────────────────────────────────────────────────────┘ │
│ Uložit do: [ NAS – Stažené ▾ ]                              [ ⬇ Stáhnout ] │
├──────────────────────────────────────────────────────────────────────────────┤
│ Aktivní: 2 / 3 souběžně     ☐ Jen moje        [⏸ Pozastavit vše] [▶ Vše]  │
│                                                                              │
│ ukazka-dovolena.zip                         fastshare · Petr · NAS – Stažené │
│ [██████████████░░░░░░░░░░]  58 %  2,3 / 4,0 GB   48 MB/s   zbývá 0:36  [⏸][✕]│
│                                                                              │
│ ukazka-film.mkv                             fastshare · Jana · NAS – Filmy   │
│ [█████░░░░░░░░░░░░░░░░░░░]  21 %  0,9 / 4,3 GB   45 MB/s   zbývá 1:15  [⏸][✕]│
│                                                                              │
│ navod.pdf                                   přímý · Petr · PC – Kancelář     │
│ ⏳ Ve frontě (čeká na volné místo)                                      [✕]  │
│                                                                              │
│ archiv.rar                                  fastshare · Jana · NAS – Stažené │
│ ⚠ Chyba: nedostatek kreditu na účtu Fastshare            [↻ Znovu] [✕]      │
│                                                                              │
│ zaloha.iso                                  přímý · Petr · NAS – Stažené     │
│ ✔ Hotovo  1,2 GB                                [⬇ Do tohoto PC] [Odebrat]  │
└──────────────────────────────────────────────────────────────────────────────┘
```

## 3. Historie

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ ⬇ Downloader       Fronta  [ Historie ]  Nastavení           Petr ▾  v1.0.0 │
├──────────────────────────────────────────────────────────────────────────────┤
│ Hledat: [dovol            ]  Uživatel: [ Všichni ▾ ]  Stav: [ Vše ▾ ]        │
├──────────────────────────────────────────────────────────────────────────────┤
│ Dokončeno          Název                    Velikost  Kdo   Cíl              │
│ 27.11. 14:52  ✔    ukazka-dovolena.zip      4,0 GB    Petr  NAS – Stažené    │
│                                        [⬇ Do PC] [↻ Znovu] [Odebrat záznam] │
│ 26.11. 20:10  ✔    dovolena-fotky.7z        820 MB    Jana  NAS – Fotky      │
│ 26.11. 19:03  ⚠    dovolena-video.mp4       –         Jana  NAS – Filmy      │
│                    Soubor byl na Fastshare smazán.     [↻ Znovu] [Odebrat]  │
├──────────────────────────────────────────────────────────────────────────────┤
│                               ‹ 1 2 3 ›                                      │
└──────────────────────────────────────────────────────────────────────────────┘
```

## 4. Nastavení

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ ⬇ Downloader       Fronta   Historie  [ Nastavení ]          Petr ▾  v1.0.0 │
├──────────────────────────────────────────────────────────────────────────────┤
│ OBECNÉ                                                                       │
│   Souběžná stahování        [ 3 ▾ ]                                          │
│   Pokusů při chybě          [ 5 ▾ ]                                          │
│                                                                              │
│ CÍLE ULOŽENÍ                                                                 │
│   ● NAS – Stažené     /data/stazene          (výchozí)     [Upravit][Smazat]│
│   ○ NAS – Filmy       /data/filmy                          [Upravit][Smazat]│
│   ○ PC – Kancelář     /data/pc-kancelar      ⚠ nedostupné  [Upravit][Smazat]│
│                                              [+ Přidat cíl] [? Jak připojit PC]
│                                                                              │
│ FASTSHARE                                                                    │
│   E-mail        [uzivatel@example.com   ]                                    │
│   Heslo         [••••••••               ]  (uloženo jen na NAS)              │
│   Stav účtu     ✔ Přihlášeno · premium · kredit 152 GB    [Ověřit znovu]    │
│                                                                              │
│ AKTUALIZACE                                                                  │
│   Automatické aktualizace   [■■ Zapnuto]                                     │
│   Nainstalováno 1.0.0 · poslední kontrola dnes 12:00 · ✔ aktuální           │
│                                                     [ Zkontrolovat nyní ]    │
│   GitHub token (jen čtení)  [••••••••••]  ✔ platný                           │
│                                                                              │
│ PŘÍSTUP                                                                      │
│   Přístupový klíč domácnosti                       [ Změnit klíč ]           │
│                                                                              │
│ DOPLNĚK DO CHROME                                                            │
│   Aktuální verze doplňku 1.0.0       [ ⬇ Stáhnout doplněk ] [? Jak nainstalovat]
│                                                                              │
│                                                              [ Uložit ]      │
└──────────────────────────────────────────────────────────────────────────────┘
```

## 5. Aktualizace

Okno během instalace (zobrazí se všem otevřeným prohlížečům):

```
┌──────────────────────────────────────────┐
│   Instaluji aktualizaci 1.1.0 …          │
│                                          │
│   [████████████░░░░░░░░]  Stahuji obraz  │
│                                          │
│   Aplikace se za chvíli restartuje.      │
│   Stránka se sama obnoví.                │
└──────────────────────────────────────────┘
```

Po restartu (pruh nahoře, jde zavřít):

```
│ ✔ Aktualizováno na verzi 1.1.0. [Co je nového]                        [✕]   │
```

Chyba:

```
│ ⚠ Aktualizace na 1.1.0 selhala: neplatný GitHub token. [Nastavení]    [✕]   │
```

## 6. Doplněk do Chrome

Kontextové menu na odkazu:

```
  ┌───────────────────────────────┐
  │ Otevřít odkaz na nové kartě   │
  │ Kopírovat adresu odkazu       │
  │ ───────────────────────────── │
  │ ⬇ Stáhnout na NAS             │
  │ ⬇ Stáhnout na NAS do… ▸ NAS – Stažené
  │                        NAS – Filmy
  │                        PC – Kancelář
  └───────────────────────────────┘
```

Popup po kliknutí na ikonu:

```
┌────────────────────────────────────┐
│ ⬇ Downloader          ● připojeno  │
├────────────────────────────────────┤
│ [ ⬇ Stáhnout tuto stránku ]        │
│ Odkazy:                            │
│ ┌────────────────────────────────┐ │
│ │                                │ │
│ └────────────────────────────────┘ │
│ Do: [ NAS – Stažené ▾ ]  [Přidat]  │
├────────────────────────────────────┤
│ ukazka-dovolena.zip   58 %  48 MB/s│
│ ukazka-film.mkv       21 %  45 MB/s│
│ navod.pdf             ve frontě    │
├────────────────────────────────────┤
│ [Otevřít Downloader]   [Nastavení] │
│ ℹ Je nová verze doplňku 1.1.0      │
└────────────────────────────────────┘
```

Nastavení doplňku:

```
┌──────────────────────────────────────────┐
│ Downloader – nastavení doplňku           │
│                                          │
│ Adresa serveru  [http://nas.local:8080]  │
│ Přístupový klíč [••••••••••       ]      │
│ Tvoje jméno     [Petr             ]      │
│ ☑ Upozornit na dokončení                 │
│ ☑ Upozornit na chybu                     │
│                                          │
│ [ Otestovat spojení ]  ✔ OK, verze 1.0.0 │
│                               [ Uložit ] │
└──────────────────────────────────────────┘
```

Notifikace ve Windows:

```
┌──────────────────────────────────────┐
│ ⬇ Downloader                         │
│ Dokončeno: ukazka-dovolena.zip       │
│ 4,0 GB → NAS – Stažené               │
└──────────────────────────────────────┘
```
