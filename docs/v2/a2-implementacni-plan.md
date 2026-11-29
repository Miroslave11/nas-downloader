# V2 – A2: Hromadné odkazy – implementační plán

> Stav: přírůstky 13–17 hotové (2026-11-27) na pokyn „udělej celý rozsah bez čekání“; ruční
> ověření uživatelem proběhne v závěrečném průchodu. Vydáno jako **0.13.0** (1.0.0 až po
> závěrečném testu V1). Grafické mockupy A2 vynechány – vzhled okna výběru navazuje na V1.

Navazuje na V1 (vydání 1.0.0). Postup stejný jako u V1: větev na přírůstek → testy + CI →
ruční test → po tvém OK merge do `main`. Ukázková data jsou vymyšlená.

| # | Přírůstek | Co přesně dělá | Automatické testy | Jak ověříš ručně |
|---|---|---|---|---|
| 13 | **Pravidla rozboru a seskupení** | `links/rules.py`: z textu/názvu odkazu titul, série, díl, kvalita (2160/1080/720/480), jazyk, velikost z textu; seskupení (seriál → série, filmy), nejlepší verze dílu podle preferencí, duplicity, „už staženo“. API `POST /api/links/analyze`. | sada ~40 vymyšlených názvů (`Serial.S02E05.2160p.CZ`, „Film (2023) 1080p dabing“, „díl 5“…), preference kvality, duplicity | Na PC přes `/api/docs` pošleš ukázkový seznam a uvidíš skupiny a předvýběr. |
| 14 | **Doplněk: sběr + okno výběru (bez AI)** | Tlačítko „Odkazy na stránce (N)“ v popupu a v kontextovém menu stránky; sběr z aktivní karty (`<a>` i adresy v textu); nová karta `vyber.html` se skupinami, zaškrtávátky, „vybrat skupinu“, „už staženo“, jedním cílem a **Stáhnout vybrané (N)**. | testy sběru nad vymyšleným HTML (node), lint | Na stránce s odkazy na Fastshare (třeba vlastní testovací stránka, kterou přiložím) otevřeš výběr, zkontroluješ skupiny a stáhneš vybrané. |
| 15 | **Claude Code v obrazu + Nastavení → AI** | Claude Code CLI v Docker obrazu (amd64 + arm64, verze připnutá), konfigurace v `/config/claude`; Nastavení → AI: zapnout, token z `claude setup-token`, preference kvality, **Ověřit AI** (krátký testovací dotaz), upozornění na konec platnosti. | smoke test v CI: `claude --version` v obou architekturách; testy API nastavení (token se nikdy nevrací) | Na PC spustíš `claude setup-token`, token vložíš v Nastavení na NAS, **Ověřit AI** → „AI funguje“. |
| 16 | **Zpřesnění AI** | `links/ai.py` + `POST /api/links/refine`: `claude -p` bez nástrojů, v prázdné složce, výstup podle JSON schématu, validace `id`, sloučení s pravidly, timeout 90 s; okno výběru ukáže „Zpřesňuji pomocí AI…“ a pak výsledek s označením „seřazeno AI“; chyba/limit → zůstane výsledek pravidel s hláškou. | testy s napodobeninou `claude` (podvržený příkaz vracející JSON / chybu / pokus o vložení cizího `id`), timeout | Na stránce s nepřehlednými názvy porovnáš výsledek pravidel a AI; vypneš AI v Nastavení → okno funguje dál. |
| 17 | **Dokumentace a vydání 1.1.0** | Uživatelský návod (A2, nastavení AI, `setup-token`), technická dokumentace, Známá omezení (osobní použití, limity, token 1 rok), „co zkontrolovat po dvou letech“; vydání 1.1.0 – zároveň další test automatické aktualizace (1.0.0 → 1.1.0). | kontrola odkazů, sken osobních údajů | NAS se sám aktualizuje na 1.1.0, doplněk ukáže novou verzi k instalaci. |

## Mockupy

Grafické mockupy na plátně *Downloader – mockupy V1* (sekce A2):

1. **Popup doplňku** s tlačítkem „Odkazy na stránce (N)“.
2. **Okno výběru** – skupiny (seriál/série, filmy, ostatní), kvalita a jazyk jako štítky,
   předvybrané 4K/1080p, „pod 1080p“, „už staženo“, duplicity, cíl a „Stáhnout vybrané (N)“,
   pruh „Zpřesňuji pomocí AI…“ / „Seřazeno AI“.
3. **Nastavení → AI** – přepínač, token, model, preference kvality, Ověřit AI, platnost tokenu.
