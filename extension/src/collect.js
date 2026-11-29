// Sběr odkazů na Fastshare z aktuální stránky.
// Soubor se vkládá do stránky přes chrome.scripting.executeScript({files: [...]});
// výsledkem je hodnota posledního výrazu. Nic na stránce nemění a nikam nic neposílá.
/* exported collectFromParts */

(function () {
  const FS_URL = /https?:\/\/(?:www\.)?fastshare\.(?:cz|com|cloud)\/[^\s"'<>()[\]{}]+/gi;
  const GENERIC = /^(st[aá]hnout|download|odkaz|link|zde|here|klikni|click|>>|»|detail|p[řr]ehr[aá]t|play)$/i;
  const MAX_CARD_TEXT = 600;

  function clean(text, max) {
    return String(text || "").replace(/\s+/g, " ").trim().slice(0, max);
  }

  /** Klíč souboru: u Fastshare číslo souboru (náhled i název vedou na stejný soubor). */
  function fileKey(url) {
    const m = /fastshare\.[a-z]+\/(\d+)(?:[/?#]|$)/i.exec(url);
    return m ? "fs:" + m[1] : url.replace(/#.*$/, "").replace(/\/+$/, "");
  }

  function meaningful(text) {
    const t = clean(text, 300);
    return t && !GENERIC.test(t) && !/^https?:\/\//i.test(t) ? t : "";
  }

  /**
   * Čistá funkce (testovatelná): z odkazů a textu stránky udělá seznam {url, text, context}.
   * anchors: [{href, text, card}] – card = text „karty“ kolem odkazu (název, rozlišení, velikost…).
   */
  function collectFromParts(anchors, bodyText) {
    const byKey = new Map();
    const order = [];
    const add = (url, text, context) => {
      const u = url.replace(/[.,;:!?]+$/, "");
      const key = fileKey(u);
      let entry = byKey.get(key);
      if (!entry) {
        entry = { url: u, text: "", context: "" };
        byKey.set(key, entry);
        order.push(entry);
      }
      const t = meaningful(text);
      if (t.length > entry.text.length) entry.text = t; // nejdelší smysluplný text odkazu
      const c = clean(context, MAX_CARD_TEXT);
      if (c.length > entry.context.length) entry.context = c;
    };
    for (const a of anchors) {
      if (!a.href) continue;
      FS_URL.lastIndex = 0;
      if (!FS_URL.test(a.href)) continue;
      add(a.href, a.text, a.card || a.context || "");
    }
    // adresy jen jako text (fóra je často neuvádějí jako odkaz)
    for (const line of String(bodyText || "").split(/\n+/)) {
      FS_URL.lastIndex = 0;
      let m;
      while ((m = FS_URL.exec(line)) !== null) {
        add(m[0], "", clean(line.replace(m[0], " "), 300));
      }
    }
    for (const e of order) {
      if (!e.text) e.text = e.context.slice(0, 300); // bez textu odkazu → text karty
    }
    return order;
  }

  /** Nejvyšší předek odkazu, který obsahuje jen tento jeden soubor (= karta / řádek). */
  function cardText(a) {
    const key = fileKey(a.href);
    let best = null;
    let node = a.parentElement;
    for (let depth = 0; node && depth < 6; depth++, node = node.parentElement) {
      const keys = new Set();
      for (const other of node.querySelectorAll("a[href]")) {
        if (/fastshare\./i.test(other.href)) keys.add(fileKey(other.href));
      }
      if (keys.size > 1 || (keys.size === 1 && !keys.has(key))) break;
      const text = node.innerText || node.textContent || "";
      if (text.length > MAX_CARD_TEXT * 2) break;
      best = text;
    }
    return best || "";
  }

  function collectPage() {
    const anchors = [];
    for (const a of document.querySelectorAll("a[href]")) {
      if (!/fastshare\./i.test(a.href)) continue;
      anchors.push({
        href: a.href,
        text: a.innerText || a.textContent || a.title || "",
        card: cardText(a),
      });
    }
    const bodyText = document.body ? document.body.innerText : "";
    return {
      title: clean(document.title, 300),
      url: location.href,
      links: collectFromParts(anchors, bodyText).slice(0, 500),
    };
  }

  globalThis.collectFromParts = collectFromParts;
  return typeof document !== "undefined" ? collectPage() : null;
})();
