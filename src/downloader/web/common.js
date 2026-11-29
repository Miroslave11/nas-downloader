"use strict";

// Sdílené pomocné funkce pro všechny stránky (bez závislostí, bez build kroku).
window.DL = (function () {
  const $ = (id) => document.getElementById(id);
  const nf1 = new Intl.NumberFormat("cs-CZ", { maximumFractionDigits: 1 });

  const ICONS = {
    pause: '<rect x="6" y="5" width="4" height="14" rx="1"/><rect x="14" y="5" width="4" height="14" rx="1"/>',
    play: '<path d="M7 4v16l13-8z"/>',
    x: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
    retry: '<path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 3v6h6"/>',
    trash: '<path d="M4 7h16"/><path d="M10 11v6"/><path d="M14 11v6"/><path d="M6 7l1 13h10l1-13"/><path d="M9 7V4h6v3"/>',
    download: '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M5 21h14"/>',
    folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    star: '<path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z"/>',
    edit: '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="m13 7 4 4"/>',
  };

  function formatBytes(n) {
    if (n === null || n === undefined) return "?";
    const units = ["B", "kB", "MB", "GB", "TB"];
    let i = 0;
    while (n >= 1000 && i < units.length - 1) { n /= 1000; i++; }
    return (i === 0 ? Math.round(n) : nf1.format(n)) + " " + units[i];
  }

  function formatEta(s) {
    if (s === null || s === undefined) return "";
    const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
    const mm = String(m).padStart(h ? 2 : 1, "0"), ss = String(sec).padStart(2, "0");
    return "zbývá " + (h ? h + ":" + mm + ":" + ss : mm + ":" + ss);
  }

  function formatDate(iso) {
    if (!iso) return "";
    const d = new Date(iso);
    const today = new Date();
    const time = d.toLocaleTimeString("cs-CZ", { hour: "2-digit", minute: "2-digit" });
    if (d.toDateString() === today.toDateString()) return "dnes " + time;
    const y = new Date(today); y.setDate(today.getDate() - 1);
    if (d.toDateString() === y.toDateString()) return "včera " + time;
    return d.toLocaleDateString("cs-CZ", { day: "numeric", month: "numeric" }) + " " + time;
  }

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined && text !== null) e.textContent = text;
    return e;
  }

  function icon(name, size) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    const s = String(size || 16);
    for (const [k, v] of Object.entries({
      width: s, height: s, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor",
      "stroke-width": "2", "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true",
    })) svg.setAttribute(k, v);
    svg.innerHTML = ICONS[name]; // pevné řetězce výše, žádná data ze serveru
    return svg;
  }

  function iconButton(iconName, title, onClick, opts) {
    const o = opts || {};
    const b = el("button", "icon-btn" + (o.text ? " icon-btn--text" : "") + (o.primary ? " icon-btn--primary" : ""));
    b.type = "button";
    b.title = title;
    b.setAttribute("aria-label", o.label || title);
    b.append(icon(iconName));
    if (o.text) b.append(document.createTextNode(o.text === true ? title : o.text));
    b.addEventListener("click", onClick);
    return b;
  }

  const OUTDATED_MSG = "Server běží ve starší verzi než tato stránka – restartuj ho";

  class ApiError extends Error {
    constructor(message, status) { super(message); this.status = status; }
  }

  async function api(method, url, body) {
    const opts = { method, headers: {}, cache: "no-store" };
    if (body !== undefined) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    const res = await fetch(url, opts);
    if (res.status === 401 && window.DL_ON_UNAUTHORIZED) window.DL_ON_UNAUTHORIZED();
    const data = await res.json().catch(() => null);
    if (!res.ok) {
      let msg = "HTTP " + res.status;
      const generic = !data || data.detail === "Not Found" || data.detail === "Method Not Allowed";
      if ((res.status === 404 || res.status === 405) && generic) msg = OUTDATED_MSG;
      else if (data && typeof data.detail === "string") msg = data.detail;
      else if (data && Array.isArray(data.detail)) msg = "Neplatné údaje";
      throw new ApiError(msg, res.status);
    }
    return data;
  }

  function banner(message) {
    const b = $("server-banner");
    if (!b) return;
    b.textContent = message || "";
    b.hidden = !message;
  }

  /**
   * Stránky (statické soubory) a server musí mít stejnou verzi. Při vývoji na PC se může
   * stát, že starý proces serveru běží dál a podává už nové stránky z disku.
   */
  async function checkVersionMatch() {
    try {
      const page = (await (await fetch("VERSION", { cache: "no-store" })).text()).trim();
      const h = await api("GET", "api/health");
      if (page && h.version && page !== h.version) {
        banner("Server běží ve verzi " + h.version + ", ale stránka je ve verzi " + page +
          ". Restartuj server – na PC znovu spusť Spustit-Downloader.cmd (starý server sám ukončí).");
        return false;
      }
    } catch {
      /* server nedostupný – ohlásí jiné části stránky */
    }
    return true;
  }
  checkVersionMatch();

  async function refreshHealth() {
    try {
      const h = await api("GET", "api/health");
      const v = $("version");
      if (v) v.textContent = "v" + h.version;
      if (h.status !== "ok") {
        banner("Některá složka není zapisovatelná – zkontroluj PUID/PGID a oprávnění podle návodu.");
      }
      return h;
    } catch {
      return null;
    }
  }

  // ---- levé menu: mobilní rozbalení a počet aktivních stahování ------------

  function initSidebar() {
    const side = $("sidebar");
    const toggle = $("menu-toggle");
    if (!side || !toggle) return;
    const back = el("div", "sidebar-backdrop");
    back.hidden = true;
    document.body.append(back);
    const setOpen = (open) => {
      side.classList.toggle("sidebar--open", open);
      back.hidden = !open;
      toggle.setAttribute("aria-expanded", String(open));
      toggle.setAttribute("aria-label", open ? "Zavřít menu" : "Otevřít menu");
    };
    toggle.addEventListener("click", () => setOpen(!side.classList.contains("sidebar--open")));
    back.addEventListener("click", () => setOpen(false));
    side.addEventListener("click", (ev) => { if (ev.target.closest("a")) setOpen(false); });
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && side.classList.contains("sidebar--open")) { setOpen(false); toggle.focus(); }
    });
  }
  initSidebar();

  const ACTIVE = ["queued", "resolving", "downloading", "paused"];

  /** Počet nedokončených stahování u položky Fronta v menu. */
  function setActiveCount(items) {
    const b = $("nav-active");
    if (!b) return;
    const n = items.filter((d) => ACTIVE.includes(d.status)).length;
    b.textContent = String(n);
    b.hidden = n === 0;
    b.title = n + " ve frontě";
  }

  let badgeTimer = null;
  function startBadgeWatch() {
    // Fronta si počet nastavuje sama při každé změně
    if (badgeTimer || document.body.dataset.page === "fronta" || !$("nav-active")) return;
    const tick = async () => {
      try { setActiveCount((await api("GET", "api/downloads")).items || []); } catch { /* nevadí */ }
    };
    tick();
    badgeTimer = setInterval(tick, 15000);
  }

  // ---- přihlášení a uživatelské menu --------------------------------------

  function goLogin() {
    const here = location.pathname.split("/").pop() + location.search;
    location.replace("login.html?next=" + encodeURIComponent(here || "./"));
  }
  window.DL_ON_UNAUTHORIZED = goLogin;

  function renderUserMenu(name) {
    const box = $("user-menu");
    if (!box) return;
    box.replaceChildren();
    const btn = el("button", "user-chip");
    btn.type = "button";
    btn.setAttribute("aria-haspopup", "true");
    btn.setAttribute("aria-expanded", "false");
    btn.append(el("span", "user-chip__avatar", name.charAt(0).toUpperCase()), el("span", null, name));
    const menu = el("div", "user-menu__list");
    menu.hidden = true;
    const rename = el("button", "user-menu__item", "Změnit jméno");
    rename.type = "button";
    rename.addEventListener("click", async () => {
      const n = prompt("Tvoje nové jméno:", name);
      if (!n || !n.trim()) return;
      try {
        const st = await api("PUT", "api/auth/me", { name: n });
        renderUserMenu(st.user);
        window.dispatchEvent(new CustomEvent("dl-user", { detail: st.user }));
      } catch (err) {
        alert(err.message);
      }
    });
    const logout = el("button", "user-menu__item", "Odhlásit");
    logout.type = "button";
    logout.addEventListener("click", async () => {
      await api("POST", "api/auth/logout").catch(() => null);
      location.replace("login.html");
    });
    menu.append(rename, logout);
    btn.addEventListener("click", () => {
      menu.hidden = !menu.hidden;
      btn.setAttribute("aria-expanded", String(!menu.hidden));
    });
    document.addEventListener("click", (ev) => {
      if (!box.contains(ev.target)) { menu.hidden = true; btn.setAttribute("aria-expanded", "false"); }
    });
    box.append(btn, menu);
  }

  // ---- aktualizace: pruh, okno „Instaluji…“, hláška po aktualizaci ---------

  let updateTimer = null;
  let installingFrom = null;

  function modal(title, bodyNodes, opts) {
    const back = el("div", "modal-backdrop");
    const box = el("div", "modal");
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-modal", "true");
    box.setAttribute("aria-label", title);
    box.append(el("h2", "modal__title", title), ...bodyNodes);
    if (!(opts && opts.blocking)) {
      const close = el("button", "btn btn--small modal__close", "Zavřít");
      close.type = "button";
      close.addEventListener("click", () => back.remove());
      box.append(close);
      back.addEventListener("click", (ev) => { if (ev.target === back) back.remove(); });
    }
    back.append(box);
    document.body.append(back);
    return back;
  }

  async function showChangelog() {
    try {
      const res = await fetch("api/changelog", { cache: "no-store" });
      const text = res.ok ? await res.text() : "Changelog není k dispozici.";
      modal("Co je nového", [el("pre", "changelog", text)]);
    } catch {
      /* nic */
    }
  }

  function installModal(u) {
    let m = document.getElementById("install-modal");
    const steps = [
      ["downloading", "Stažení nové verze"],
      ["installing", "Instalace a restart aplikace"],
      ["restart", "Kontrola, že vše běží"],
    ];
    const order = { downloading: 0, installing: 1, restart: 2 };
    const current = order[u.phase] ?? 2;
    const list = el("ol", "steps");
    steps.forEach(([, label], i) => {
      list.append(el("li", "steps__item" + (i < current ? " steps__item--done" : i === current ? " steps__item--now" : ""), label));
    });
    const bar = el("div", "bar");
    const fill = el("div", "bar__fill bar__fill--anim");
    fill.style.width = (30 + current * 30) + "%";
    bar.append(fill);
    const note = el("p", "muted", "Aplikace se za chvíli restartuje a stránka se sama obnoví. Rozpracovaná stahování po restartu navážou.");
    if (m) m.remove();
    m = modal("Instaluji aktualizaci " + (u.available || "") + "…", [bar, list, note], { blocking: true });
    m.id = "install-modal";
  }

  async function waitForRestart() {
    for (;;) {
      await new Promise((r) => setTimeout(r, 2000));
      try {
        const h = await api("GET", "api/health");
        if (h.version !== installingFrom) { location.reload(); return; }
      } catch {
        installModal({ phase: "restart" }); // server se právě restartuje
      }
    }
  }

  function updateBanner(kind, text, buttons) {
    const box = $("update-banner");
    if (!box) return;
    box.className = "banner banner--" + kind;
    box.replaceChildren(el("span", "banner__text", text), ...buttons);
    box.hidden = false;
  }

  function bannerButton(label, onClick, primary) {
    const b = el("button", "btn btn--small" + (primary ? " btn--primary" : ""), label);
    b.type = "button";
    b.addEventListener("click", onClick);
    return b;
  }

  function renderUpdate(u) {
    const box = $("update-banner");
    if (u.phase === "downloading" || u.phase === "installing") {
      if (!installingFrom) { installingFrom = u.current; waitForRestart(); }
      installModal(u);
      return;
    }
    if (!box) return;
    const ack = async () => { await api("POST", "api/update/ack").catch(() => null); box.hidden = true; };
    if (u.phase === "available") {
      updateBanner("info",
        "Je dostupná verze " + u.available + ". " +
        (u.auto ? "Nainstaluje se sama, až nebude nic stahovat." : "Automatické aktualizace jsou vypnuté."),
        [bannerButton("Co je nového", showChangelog), bannerButton("Instalovat teď", async () => {
          try { renderUpdate(await api("POST", "api/update/install")); } catch (err) { alert(err.message); }
        }, true)]);
    } else if (u.phase === "done") {
      updateBanner("ok", "Aktualizováno na verzi " + u.current + ".",
        [bannerButton("Co je nového", showChangelog), bannerButton("Zavřít", ack)]);
    } else if (u.phase === "error" && u.message) {
      updateBanner("err", "Aktualizace: " + u.message,
        [bannerButton("Nastavení", () => { location.href = "nastaveni.html#aktualizace"; }), bannerButton("Zavřít", ack)]);
    } else {
      box.hidden = true;
    }
  }

  async function pollUpdate() {
    try {
      renderUpdate(await api("GET", "api/update"));
    } catch {
      /* server nedostupný – řeší ostatní části stránky */
    }
  }

  function startUpdateWatch() {
    if (updateTimer) return;
    pollUpdate();
    updateTimer = setInterval(pollUpdate, 30000);
  }

  /** Ověří přihlášení; nepřihlášeného pošle na login.html. Vrací jméno uživatele. */
  async function requireLogin() {
    try {
      const st = await api("GET", "api/auth/status");
      if (!st.authenticated) { goLogin(); return null; }
      renderUserMenu(st.user);
      window.dispatchEvent(new CustomEvent("dl-user", { detail: st.user }));
      startUpdateWatch();
      startBadgeWatch();
      return st.user;
    } catch {
      return null;
    }
  }

  return {
    $, el, icon, iconButton, api, ApiError, banner, refreshHealth, requireLogin,
    formatBytes, formatEta, formatDate, nf1, renderUpdate, showChangelog, setActiveCount,
  };
})();
