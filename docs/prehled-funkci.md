# Přehled funkcí a vzorců

## Funkce

| Oblast | Funkce |
|---|---|
| Stahování | přímé http/https odkazy, Fastshare (premium), více odkazů najednou |
| Spolehlivost | navazování přes HTTP Range, opakování s rostoucí pauzou, obnova po restartu, kontrola volného místa |
| Fronta | limit souběžných stahování, pauza / pokračování / zrušení / znovu / odebrání, vše najednou, živý průběh (SSE) |
| Cíle | pojmenované složky v `/data`, výchozí cíl, složka z PC se značkou připojení, „Do tohoto PC“ |
| Uživatelé | společný klíč domácnosti, jméno u stahování, filtr „Jen moje“ |
| Historie | hledání, filtry podle uživatele a stavu, stránkování, znovu stáhnout |
| Doplněk Chrome | kontextové menu, popup s frontou, upozornění, odznak, kontrola nové verze |
| Aktualizace | automatické přes GitHub Releases + ghcr.io, okno „Instaluji…“, hláška po aktualizaci |
| Rozhraní | levé menu s podstránkami nastavení (na telefonu pod ☰), vzhledy Světlý / Tmavý / Sklo / Tmavé sklo, volba Podle systému |
| Hromadné odkazy | sběr odkazů na Fastshare ze stránky, seskupení dílů a verzí, předvýběr kvality, duplicity, „už staženo“, volitelně zpřesnění AI (Claude přes předplatné) |

## Vzorce a pravidla

### Průběh

```
průběh [%] = staženo / celková_velikost × 100          (zaokrouhleno na 0,1 %)
```

Celková velikost pochází z hlavičky `Content-Length` (celé stažení) nebo z `Content-Range`
(navázání, `bytes začátek-konec/celkem`). Neznámá velikost → průběh se nezobrazí.

### Rychlost a zbývající čas

Rychlost je klouzavý průměr přes posledních **5 sekund** (vzorky po každém bloku 256 kB):

```
rychlost [B/s] = (staženo_teď − staženo_před_≤5_s) / (čas_teď − čas_vzorku)
zbývá [s]      = (celková_velikost − staženo) / rychlost
celková rychlost fronty = součet rychlostí běžících stahování
```

Velikosti se zobrazují v desítkové soustavě (1 kB = 1000 B, 1 MB = 10⁶ B, 1 GB = 10⁹ B) –
stejně jako je uvádí Fastshare a výrobci disků.

### Opakování po chybě

| Pokus | Pauza před dalším pokusem |
|---|---|
| 1 → 2 | 5 s |
| 2 → 3 | 15 s |
| 3 → 4 | 45 s |
| 4 → 5 | 120 s |
| 5 | konec – stav **Chyba** (`MAX_ATTEMPTS`, výchozí 5) |

Opakuje se jen u dočasných chyb (výpadek sítě, časový limit, HTTP 429 a 5xx, údržba Fastshare,
nedostupný cíl). Trvalé chyby (404, 403, smazaný soubor, nedostatek kreditu, špatné heslo,
málo místa) se neopakují.

### Navazování

```
offset = velikost souboru .nasdl-<id>.part
požadavek: Range: bytes=<offset>-
206 a Content-Range začíná offsetem → připojí se ke .part
200 (server Range neumí)            → stahuje se od začátku
416 a offset = celková velikost     → soubor je hotový
```

### Název souboru

1. `Content-Disposition` (`filename*` v UTF-8 má přednost), 2. název z hostingu (Fastshare),
3. poslední část adresy. Zakázané znaky `<>:"/\|?*` → `_`, max. 200 znaků (přípona zůstane),
rezervovaná jména Windows (`CON`, `NUL`…) dostanou `_`. Existuje-li soubor, vznikne
`název (2).přípona`, `název (3).přípona`, … (`archiv.tar.gz` → `archiv (2).tar.gz`).

### Hromadné odkazy – předvýběr

```
pro každý díl seriálu (nebo každý film) mezi jeho verzemi:
  vyřaď duplicity (stejné číslo souboru Fastshare) a „už staženo / ve frontě“
  nejlepší = max podle (kvalita == preferovaná, kvalita ≥ minimum, prostorový zvuk*,
                        výše kvality, čeština)        * jen při „Preferovat prostorový zvuk“
  předvyber nejlepší, pokud kvalita ≥ minimum
    (neznámá kvalita: jen když jiná verze dílu není)
výchozí: minimum 1080p, preferovaná 4K (2160p) – Nastavení → AI a hromadné odkazy
```

Kvalita z rozlišení v kartě náhledu (má přednost před značkou v názvu), podle výšky nebo
šířky: výška ≥ 2000 nebo šířka ≥ 3800 → 2160; ≥ 1400 / 2500 → 1440; ≥ 1000 / 1900 → 1080;
≥ 700 / 1260 → 720; výška ≥ 540 → 576; jinak 480 (SD).
Prostorový zvuk: `5.1`, `7.1`, `6ch`, `DTS`, `AC3`, `DD+`, `Atmos`, `TrueHD`; stereo: `2.0`.

**Podrobnosti ze stránky souboru** (načtou se po otevření okna výběru, mají přednost před
odhadem z názvu): rozlišení a délka (`vf-resdur`), kodek videa, zvuková stopa s nejvíce kanály
(`vf-tech-col`: kodek, počet kanálů, layout – prostorový = víc než 2 kanály nebo layout 5.1/7.1),
hodnocení palci (`score_video`, jen když ho stránka ukazuje) a počet komentářů. Nejvýš 200
stránek na okno, 4 souběžně, mezipaměť na serveru 12 h.

Kvalita z názvu: `2160p/4K/UHD` → 2160, `1440p`, `1080p/FullHD` → 1080, `720p` → 720,
`576p`, `480p/DVD/SD` → 480. Díl: `S02E05`, `2x05`, „2. série“, „díl 5“, „epizoda 5“, „part 5“.
AI (je-li zapnutá) přepíše titul, sérii, díl, kvalitu a jazyk tam, kde je zná; zbytek zůstane
z pravidel a předvýběr se spočítá stejně.

### Fronta a historie

- Pořadí ve frontě: stahuje se → připravuje se → pozastaveno → ve frontě → chyba → hotovo → zrušeno.
- Hotové a zrušené položky zmizí z Fronty **24 h** po dokončení (zůstávají v Historii).
- Historie: nejnovější nahoře, 20 položek na stránku.

### Kredit Fastshare

Čte se ze stránky profilu: `152.30 GB` → 152 300 000 000 B (desítkově). „Active until DD.MM.YYYY“
nebo „Unlimited downloading“ = neomezeně.

### Automatické aktualizace

```
každých 6 h (první 2 min po startu):
  nejnovější = max(tagy obrazu ve tvaru X.Y.Z)
  pokud nejnovější > běžící verze:
      pokud nic nestahuje  → instalovat
      jinak čekat, nejvýš 24 h → instalovat (stahování po restartu navážou)
```

### Ochrana přístupu

- Klíč: scrypt (N = 2¹⁴, r = 8, p = 1, sůl 16 B), nikdy se neukládá v čitelné podobě.
- Přihlášení: cookie `dl_session` = data + HMAC-SHA256 tajemstvím serveru, platnost 1 rok,
  `HttpOnly`, `SameSite=Lax`. Změna klíče vymění tajemství → všechna přihlášení končí.
- Hádání klíče: po 10 chybách z jedné adresy během 10 minut odpověď 429; každá chyba +0,5 s.
