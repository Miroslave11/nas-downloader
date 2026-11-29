# V2 – A2: Hromadné odkazy – metaplán (návrh)

## Přehled

```
 Chrome (PC)                                     Synology NAS
 ┌───────────────────────────────────┐          ┌───────────────────────────────────────────────┐
 │ stránka s odkazy                  │          │ nas-downloader                                │
 │   ▲ 1. klik: „Odkazy na stránce“  │          │                                               │
 │   │    sběr (executeScript,       │          │  POST /api/links/analyze ─► links/rules.py    │
 │   │    jen aktivní karta)         │  2. HTTP │    (okamžitě, bez AI)       seskupení, kvalita │
 │ okno výběru (stránka doplňku) ────┼─────────►│                             duplicity, „už    │
 │   skupiny ☑, cíl, „Stáhnout (N)“  │          │                             staženo“          │
 │                                   │  3. HTTP │  POST /api/links/refine ─► links/ai.py        │
 │   ◄── zpřesněno AI (5–15 s) ──────┼─────────►│    (volitelně)               │ subprocess     │
 │                                   │          │                              ▼                │
 │   4. Stáhnout vybrané ────────────┼─────────►│  POST /api/downloads   claude -p --json-schema│
 └───────────────────────────────────┘          │  (stávající fronta)    (Claude Code, token     │
                                                │                         z předplatného)        │
                                                └──────────────────────────────┼────────────────┘
                                                                               ▼
                                                                      Claude (předplatné)
```

## Komponenty

| Komponenta | Úloha | Technologie |
|---|---|---|
| **Doplněk – sběr** | Na kliknutí projde aktivní kartu: odkazy `<a>` na Fastshare + adresy Fastshare v textu stránky (fóra je často nemají jako odkaz), text odkazu a kousek okolí (nadpis, řádek seznamu). | `chrome.scripting.executeScript` + oprávnění `activeTab`, `scripting` (žádný přístup ke všem webům) |
| **Doplněk – okno výběru** | Nová karta `vyber.html` uvnitř doplňku: ukáže výsledek pravidel hned, pak vyměnit za zpřesnění AI. Přihlašuje se stejně jako doplněk (klíč). | HTML/JS jako popup, sdílí `api.js` |
| **Server – pravidla** `links/rules.py` | Rozbor názvu (titul, série, díl, kvalita 2160/1080/720…, jazyk, přípona, velikost z textu), seskupení, výběr nejlepší verze dílu podle preferencí, duplicity, „už staženo“ (dotaz do DB). | čistý Python, bez sítě, plně testovatelný |
| **Server – AI** `links/ai.py` | Pošle Claude Code seznam `{id, text, název}` + název stránky, chce JSON podle schématu (skupiny, série, díly, kvalita, jazyk). Výsledek ověří (jen známá `id`) a sloučí s pravidly. | `claude -p --output-format json --json-schema …`, `asyncio` subprocess, timeout 90 s |
| **Server – API** `api/links.py` | `POST /api/links/analyze` (pravidla), `POST /api/links/refine` (AI), `GET/PUT /api/ai` (nastavení, test). Vše za přihlášením. | FastAPI |
| **Nastavení → AI** | Zapnout/vypnout, token z `claude setup-token`, model (výchozí rychlý a levný na limity), preference kvality (min. 1080p, preferovat 4K), tlačítko **Ověřit AI**, upozornění na konec platnosti tokenu. | web UI |
| **Claude Code v obrazu** | CLI nainstalované při sestavení Docker obrazu (verze připnutá, vlastní automatické aktualizace vypnuté – aktualizuje se s aplikací). Konfigurace v `/config/claude`. | nativní instalátor, amd64 + arm64 |

## Datový model

Bez nových tabulek – analýza je bezstavová (doplněk pošle odkazy, server vrátí výsledek).

```
settings:  ai_enabled, ai_model, quality_min (1080), quality_prefer (2160)
secrets:   claude_oauth_token  (jen /config/secrets.json, 0600, API ho nevrací)

výsledek analýzy:
  groups[]: { key, title, kind (serie|film|jine), season?, items[] }
  items[]:  { id, url, label, episode?, quality?, lang[], size_text?,
              duplicate_of?, already_downloaded, preselect, reason }
  source:   "rules" | "ai"
```

## Klíčová rozhodnutí

- **AI přes Claude Code, ne API** (rozhodnutí uživatele): `claude -p` *bez* `--bare`
  (bare režim token předplatného nečte), token v `CLAUDE_CODE_OAUTH_TOKEN` jen pro tento proces.
- **Bezpečnost vstupu z webu:** texty odkazů jsou nedůvěryhodné (mohou obsahovat „pokyny“ pro AI).
  Claude Code proto běží **bez nástrojů** (žádné soubory, příkazy ani web), v prázdné dočasné
  složce, výstup je vynucený JSON schématem a server přijme jen `id` odkazů, které sám poslal.
  AI nikdy nespouští stahování – jen navrhuje předvýběr, rozhoduje uživatel.
- **Pravidla vždy první:** okno je použitelné hned a funguje i bez AI / při výpadku / po
  vyčerpání limitů předplatného.
- **Kvalita:** předvybere se nejvyšší dostupná ≥ `quality_min`, přednost `quality_prefer`;
  nižší než minimum je vidět, ale nepředvybraná („pod 1080p“). Bez údaje o kvalitě → předvybráno
  jen tehdy, když jiná verze dílu není.
- **Verze:** A2 vyjde jako **1.1.0** (po vydání 1.0.0); doplněk i server mají stejnou verzi.

## Rizika

| Riziko | Opatření |
|---|---|
| Claude Code v Dockeru na ARM / velikost obrazu | ověřit v 1. přírůstku (smoke test v CI pro amd64 i arm64); případně samostatný kontejner |
| Odezva a limity předplatného | AI jen na tlačítko/po kliknutí, malý vstup (texty odkazů), výsledek pravidel hned |
| Prompt injection z textů stránky | bez nástrojů, JSON schéma, validace `id`, uživatel potvrzuje |
| Změna CLI / podmínek předplatného | izolace v `links/ai.py`, fallback na pravidla, kapitola „Co zkontrolovat po dvou letech“ |
