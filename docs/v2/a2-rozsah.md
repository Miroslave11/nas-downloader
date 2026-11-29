# V2 – A2: Hromadné odkazy z doplňku – rozsah (odsouhlaseno 2026-11-27)

Na stránce s mnoha odkazy na Fastshare (fórum, článek, seznam dílů) doplněk po kliknutí najde
odkazy, seskupí je (seriál / série / díly, filmy), označí duplicity a horší kvalitu a nabídne
výběr ke stažení na NAS.

## Musí umět

1. **Jen po kliknutí** – tlačítko „Odkazy na stránce (N)“ v popupu doplňku a pravé tlačítko na
   stránce → „Najít odkazy ke stažení“. Doplněk nepotřebuje přístup ke všem webům.
2. **Jen odkazy na Fastshare.**
3. **Seskupení pravidly (vždy)** – díly a série (`S02E05`, „díl 5“), kvalita (`2160p`/`4K`,
   `1080p`, `720p`), jazyk (CZ / dabing / titulky), duplicity.
4. **Zpřesnění AI (volitelné)** přes **měsíční předplatné Claude** uživatele – Claude Code v
   neinteraktivním režimu na NAS, token z `claude setup-token` uložený jen na NAS. Posílá se jen
   název stránky a texty/názvy odkazů. Když AI selže nebo je vypnutá, zůstane výsledek pravidel.
5. **Předvýběr kvality** – je-li 4K, vybere se 4K; jinak 1080p; nižší kvalita je vidět,
   nepředvybírá se a je označená „pod 1080p“. Měnitelné v Nastavení.
6. **Okno výběru** v nové kartě – skupiny se zaškrtávátky, „vybrat celou skupinu“,
   „už staženo“, **jeden cíl** pro celý výběr, **Stáhnout vybrané (N)**.
7. **Nic se nestahuje samo.**

## Mimo rozsah

Jiné hostingy než Fastshare · automatické nabízení při načtení stránky · cíl pro každou skupinu
zvlášť · velikost/cena v kreditu u každého odkazu (C1) · třídění do složek podle obsahu (A1) ·
procházení dalších stránek webu.

## Omezení AI přes předplatné

- Jen **osobní použití** – produkt pro jiné lidi by musel používat API klíč.
- Čerpá limity předplatného (sdílené s běžným používáním Claude).
- Odezva cca 5–15 s (start Claude Code) → okno ukáže hned výsledek pravidel, AI ho zpřesní.
- Token platí 1 rok.
