# Doplněk do Chrome

Doplněk pošle odkaz na NAS jedním kliknutím – bez otevírání webového rozhraní.

## Instalace (jednou na každém PC)

1. Stáhni si doplněk:
   - z webového rozhraní: **Nastavení → Přístup a doplněk → Stáhnout doplněk** (zip),
   - nebo z GitHub Release (`nas-downloader-extension-<verze>.zip`).
2. Zip rozbal do trvalé složky, např. `Dokumenty\NAS Downloader doplněk`
   (složku pak nemaž – Chrome si doplněk načítá právě z ní).
3. V Chrome otevři `chrome://extensions`, vpravo nahoře zapni **Režim pro vývojáře**.
4. **Načíst rozbalené** → vyber rozbalenou složku (tu, ve které je `manifest.json`).
5. Otevře se nastavení doplňku: vyplň **adresu serveru** (např. `http://nazev-nas.local:8080`),
   **přístupový klíč** domácnosti a **své jméno** → **Uložit**. Chrome se zeptá na povolení
   přístupu k serveru – povol ho.
6. Ikonu doplňku si připni na lištu (dílek skládačky → špendlík).

## Používání

- **Pravým tlačítkem na odkaz → Stáhnout na NAS** – odkaz se přidá do výchozího cíle.
- **Stáhnout na NAS do… → cíl** – když je cílů víc.
- **Ikona v liště** – stáhnout aktuální stránku, vložit více odkazů, vybrat cíl a vidět frontu.

### Hromadné odkazy

- **Ikona → Odkazy na stránce (N)** – N je počet odkazů na Fastshare na aktuální stránce.
- **Pravým tlačítkem na stránku → Najít odkazy ke stažení na NAS…**
- Otevře se okno výběru (nová karta) – viz [uživatelský návod](uzivatelsky-navod.md#hromadné-odkazy-z-doplňku).

Doplněk čte stránku **jen po tvém kliknutí** (oprávnění `activeTab` a `scripting`), nikdy sám.

## Aktualizace doplňku

Chrome ručně nainstalované doplňky neaktualizuje sám. Když je na serveru novější verze,
doplněk to ukáže v okně ikony („Je nová verze doplňku“). Stáhni nový zip, rozbal ho
**do stejné složky** (přepsat soubory) a na `chrome://extensions` u doplňku klikni na ↻.
Nastavení zůstane zachované.

Verze 0.13 přidala oprávnění `scripting` – Chrome může po ↻ doplněk dočasně vypnout a požádat
o potvrzení nového oprávnění. Potvrď ho na `chrome://extensions`.
