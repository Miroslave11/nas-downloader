"use strict";

(function () {
  const { $, el, iconButton, api, refreshHealth, formatBytes } = window.DL;

  let editingId = null;

  function status(id, text, ok) {
    const s = $(id);
    s.textContent = text;
    s.className = "form-status" + (text ? (ok ? " form-status--ok" : " form-status--err") : "");
  }

  // ---- podstránky (#stahovani, #fastshare, …) -------------------------------

  const SUBS = {
    stahovani: "Stahování",
    fastshare: "Fastshare",
    ai: "AI a hromadné odkazy",
    vzhled: "Vzhled",
    pristup: "Přístup a doplněk",
    aktualizace: "Aktualizace",
  };
  const ALIASES = { obecne: "stahovani", cile: "stahovani", doplnek: "pristup" };

  function showSubpage() {
    let key = decodeURIComponent(location.hash.slice(1));
    key = ALIASES[key] || key;
    if (!Object.hasOwn(SUBS, key)) key = "stahovani";
    for (const box of document.querySelectorAll("[data-subpage]")) box.hidden = box.dataset.subpage !== key;
    for (const a of document.querySelectorAll("[data-sub]")) {
      const on = a.dataset.sub === key;
      a.classList.toggle("side-nav__sublink--active", on);
      if (on) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    }
    $("sub-title").textContent = SUBS[key];
    document.title = SUBS[key] + " – Nastavení – Downloader";
  }
  window.addEventListener("hashchange", () => { showSubpage(); window.scrollTo(0, 0); });
  showSubpage();

  // ---- vzhled (uložený v prohlížeči, viz theme.js) ---------------------------

  const theme = window.DL_THEME;
  function loadTheme() {
    const s = theme.read();
    const current = theme.THEMES.includes(s.theme) ? s.theme : "svetly";
    for (const r of document.querySelectorAll('input[name="theme"]')) r.checked = r.value === current;
    $("theme-auto").checked = s.auto;
  }
  for (const r of document.querySelectorAll('input[name="theme"]')) {
    r.addEventListener("change", () => { if (r.checked) theme.save(r.value); });
  }
  $("theme-auto").addEventListener("change", () => theme.save(undefined, $("theme-auto").checked));
  window.addEventListener("storage", loadTheme);
  loadTheme();

  // ---- obecné --------------------------------------------------------------

  async function loadGeneral() {
    try {
      const g = await api("GET", "api/settings");
      $("max-concurrent").value = String(g.max_concurrent);
    } catch (err) {
      status("general-status", err.message, false);
    }
  }

  $("general-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    try {
      await api("PUT", "api/settings", { max_concurrent: parseInt($("max-concurrent").value, 10) });
      status("general-status", "Uloženo", true);
    } catch (err) {
      status("general-status", err.message, false);
    }
  });

  // ---- cíle ----------------------------------------------------------------

  function renderTargets(targets) {
    const list = $("target-list");
    list.replaceChildren();
    if (!targets.length) {
      list.append(el("li", "muted", "Zatím žádný cíl. Přidej první níže."));
      return;
    }
    for (const t of targets) {
      const li = el("li", "target");
      const iconBox = el("span", "target__icon");
      iconBox.append(window.DL.icon("folder", 18));
      const text = el("div", "target__text");
      text.append(el("span", "target__name", t.name), el("code", "target__path", t.display_path));
      const pill = t.is_default
        ? el("span", "pill pill--info", "Výchozí")
        : t.available ? el("span", "pill pill--ok", "Dostupné") : el("span", "pill pill--warn", "Nedostupné");
      const info = el("span", "target__info muted",
        t.available ? (t.free_bytes !== null ? "volno " + formatBytes(t.free_bytes) : "") : t.problem);
      const actions = el("div", "item__actions");
      if (!t.is_default) {
        actions.append(iconButton("star", "Nastavit jako výchozí", () => save(t.id, { ...t, is_default: true }),
          { label: "Nastavit jako výchozí: " + t.name }));
      }
      actions.append(iconButton("edit", "Upravit", () => startEdit(t), { label: "Upravit: " + t.name }));
      actions.append(iconButton("trash", "Smazat", () => remove(t), { label: "Smazat cíl: " + t.name }));
      li.append(iconBox, text, pill, info, actions);
      list.append(li);
    }
  }

  async function loadTargets() {
    try {
      renderTargets((await api("GET", "api/targets")).targets);
      const folders = (await api("GET", "api/folders")).folders;
      $("folders").replaceChildren(...folders.map((f) => { const o = el("option"); o.value = f; return o; }));
    } catch (err) {
      status("target-status", err.message, false);
    }
  }

  async function save(id, t) {
    const body = { name: t.name, path: t.path, is_default: !!t.is_default };
    try {
      const data = id === null ? await api("POST", "api/targets", body) : await api("PUT", "api/targets/" + id, body);
      renderTargets(data.targets);
      status("target-status", id === null ? "Cíl přidán" : "Uloženo", true);
      return true;
    } catch (err) {
      status("target-status", err.message, false);
      return false;
    }
  }

  async function remove(t) {
    if (!confirm("Smazat cíl „" + t.name + "“?\nSoubory ve složce zůstanou, smaže se jen záznam v aplikaci.")) return;
    try {
      renderTargets((await api("DELETE", "api/targets/" + t.id)).targets);
      status("target-status", "Cíl smazán", true);
      if (editingId === t.id) resetForm();
    } catch (err) {
      status("target-status", err.message, false);
    }
  }

  function startEdit(t) {
    editingId = t.id;
    $("t-name").value = t.name;
    $("t-path").value = t.path;
    $("t-default").checked = t.is_default;
    $("target-form-title").textContent = "Upravit cíl „" + t.name + "“";
    $("t-submit").textContent = "Uložit změny";
    $("t-cancel").hidden = false;
    $("t-name").focus();
  }

  function resetForm() {
    editingId = null;
    $("target-form").reset();
    $("target-form-title").textContent = "Přidat cíl";
    $("t-submit").textContent = "Přidat cíl";
    $("t-cancel").hidden = true;
  }

  $("target-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const ok = await save(editingId, {
      name: $("t-name").value,
      path: $("t-path").value,
      is_default: $("t-default").checked,
    });
    if (ok) resetForm();
  });
  $("t-cancel").addEventListener("click", resetForm);

  // ---- Fastshare -----------------------------------------------------------

  function fsPill(text, tone) {
    const p = $("fs-pill");
    p.textContent = text;
    p.className = "pill pill--" + tone;
    p.hidden = !text;
  }

  function fsShow(acc) {
    $("fs-login").value = acc.login || "";
    $("fs-password").value = "";
    $("fs-password").placeholder = acc.has_password ? "•••••••• (beze změny)" : "";
    $("fs-check").hidden = !acc.configured;
    $("fs-delete").hidden = !acc.configured;
    if (!acc.configured) fsPill("Nenastaveno", "neutral");
  }

  function fsShowCheck(r) {
    $("fs-stats").hidden = false;
    $("fs-credit").textContent = r.unlimited ? "neomezeně" : (r.credit_bytes !== null ? formatBytes(r.credit_bytes) : "–");
    $("fs-valid").textContent = r.valid_until ? "do " + new Date(r.valid_until).toLocaleDateString("cs-CZ") : (r.unlimited ? "neomezeně" : "dle kreditu");
    $("fs-checked").textContent = window.DL.formatDate(r.checked_at);
    fsPill(r.premium ? "Přihlášeno · premium" : "Přihlášeno · bez kreditu", r.premium ? "ok" : "warn");
  }

  async function fsCheck() {
    status("fs-status", "Ověřuji účet…", true);
    try {
      fsShowCheck(await api("POST", "api/fastshare/check"));
      status("fs-status", "", true);
    } catch (err) {
      fsPill("Chyba přihlášení", "err");
      status("fs-status", err.message, false);
    }
  }

  async function loadFastshare() {
    try {
      const acc = await api("GET", "api/fastshare");
      fsShow(acc);
      if (acc.configured) fsCheck();
    } catch (err) {
      status("fs-status", err.message, false);
    }
  }

  $("fs-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    try {
      const body = { login: $("fs-login").value.trim() };
      if ($("fs-password").value) body.password = $("fs-password").value;
      fsShow(await api("PUT", "api/fastshare", body));
      await fsCheck();
    } catch (err) {
      status("fs-status", err.message, false);
    }
  });
  $("fs-check").addEventListener("click", fsCheck);
  $("fs-delete").addEventListener("click", async () => {
    if (!confirm("Odebrat účet Fastshare z aplikace?")) return;
    try {
      fsShow(await api("DELETE", "api/fastshare"));
      $("fs-stats").hidden = true;
      status("fs-status", "Účet odebrán", true);
    } catch (err) {
      status("fs-status", err.message, false);
    }
  });

  // ---- AI ------------------------------------------------------------------

  function showAi(a) {
    $("ai-enabled").checked = a.switch;
    $("ai-model").value = a.model;
    $("q-min").value = String(a.quality_min);
    $("q-prefer").value = String(a.quality_prefer);
    $("prefer-surround").checked = a.prefer_surround;
    $("ai-token").value = "";
    $("ai-token").placeholder = a.has_token
      ? "Token je uložený. Pro výměnu sem vlož nový výpis claude setup-token."
      : "Sem vlož celý výstup příkazu claude setup-token";
    $("ai-delete").hidden = !a.has_token;
    $("ai-test").disabled = !a.has_token;
    $("ai-cli").textContent = a.cli_available
      ? "Claude Code " + (a.cli_version || "") + " je připraven."
      : "Claude Code na serveru chybí – AI nepůjde použít.";
    let info = "Stačí vložit celý výpis – token si aplikace najde sama. Uloží se jen na NAS a nikdy se nezobrazí.";
    if (a.has_token && a.token_expires) {
      info = "Token uložen " + window.DL.formatDate(a.token_set_at) + ", platí přibližně do " +
        new Date(a.token_expires).toLocaleDateString("cs-CZ") + ".";
    }
    $("ai-token-info").textContent = info;
    const p = $("ai-pill");
    p.hidden = false;
    if (a.enabled && a.token_days_left !== null && a.token_days_left < 30) {
      p.textContent = "Token brzy vyprší (" + Math.max(0, a.token_days_left) + " dní)";
      p.className = "pill pill--warn";
    } else if (a.enabled) {
      p.textContent = "Zapnuto";
      p.className = "pill pill--ok";
    } else {
      p.textContent = "Vypnuto – jen pravidla";
      p.className = "pill pill--neutral";
    }
  }

  async function loadAi() {
    try {
      showAi(await api("GET", "api/ai"));
    } catch (err) {
      status("ai-status", err.message, false);
    }
  }

  async function saveAi(extra) {
    const body = {
      model: $("ai-model").value,
      quality_min: parseInt($("q-min").value, 10),
      quality_prefer: parseInt($("q-prefer").value, 10),
      prefer_surround: $("prefer-surround").checked,
      ...extra,
    };
    if ($("ai-token").value.trim()) body.token = $("ai-token").value.trim();
    showAi(await api("PUT", "api/ai", body));
  }

  $("ai-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    try {
      await saveAi({});
      status("ai-status", "Uloženo", true);
    } catch (err) {
      status("ai-status", err.message, false);
    }
  });
  $("ai-enabled").addEventListener("change", async () => {
    try {
      await saveAi({ enabled: $("ai-enabled").checked });
      status("ai-status", $("ai-enabled").checked ? "AI zapnuta" : "AI vypnuta – zůstávají pravidla", true);
    } catch (err) {
      $("ai-enabled").checked = false;
      status("ai-status", err.message, false);
    }
  });
  $("ai-test").addEventListener("click", async () => {
    status("ai-status", "Ověřuji… (několik sekund)", true);
    try {
      const r = await api("POST", "api/ai/test");
      status("ai-status", r.ok ? "AI funguje (" + r.seconds + " s, model " + r.model + ")" : "AI odpověděla neočekávaně", r.ok);
    } catch (err) {
      status("ai-status", err.message, false);
    }
  });
  $("ai-delete").addEventListener("click", async () => {
    if (!confirm("Odebrat token předplatného? AI se vypne.")) return;
    try {
      showAi(await api("DELETE", "api/ai/token"));
      status("ai-status", "Token odebrán", true);
    } catch (err) {
      status("ai-status", err.message, false);
    }
  });

  // ---- aktualizace ---------------------------------------------------------

  const PHASES = {
    disabled: "vypnuto (vývojový režim)",
    idle: "zatím nekontrolováno",
    checking: "kontroluji…",
    up_to_date: "aktuální",
    available: "dostupná nová verze",
    downloading: "stahuji…",
    installing: "instaluji…",
    done: "aktualizováno",
    error: "chyba",
  };

  function showUpdate(u) {
    $("upd-auto").checked = u.auto;
    $("upd-auto").disabled = !u.enabled;
    $("upd-current").textContent = u.current;
    $("upd-last").textContent = u.last_check ? window.DL.formatDate(u.last_check) : "–";
    let state = PHASES[u.phase] || u.phase;
    if (u.phase === "available") state = "dostupná " + u.available;
    if (u.phase === "error" && u.message) state = "chyba: " + u.message;
    $("upd-state").textContent = state;
    $("upd-updater").textContent = u.updater.running ? "běží" : "nenalezen";
    $("upd-user").value = u.registry_user || "";
    $("upd-token").placeholder = u.has_token ? "•••••••• (beze změny)" : "";
    $("upd-check").disabled = !u.enabled;
    window.DL.renderUpdate(u);
  }

  async function loadUpdate() {
    try {
      showUpdate(await api("GET", "api/update"));
    } catch (err) {
      status("upd-status", err.message, false);
    }
  }

  $("upd-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const body = { registry_user: $("upd-user").value.trim() };
    if ($("upd-token").value) body.registry_token = $("upd-token").value.trim();
    try {
      showUpdate(await api("PUT", "api/update/settings", body));
      $("upd-token").value = "";
      status("upd-status", "Uloženo", true);
    } catch (err) {
      status("upd-status", err.message, false);
    }
  });
  $("upd-auto").addEventListener("change", async () => {
    try {
      showUpdate(await api("PUT", "api/update/settings", { auto: $("upd-auto").checked }));
      status("upd-status", $("upd-auto").checked ? "Automatické aktualizace zapnuty" : "Automatické aktualizace vypnuty", true);
    } catch (err) {
      status("upd-status", err.message, false);
    }
  });
  $("upd-check").addEventListener("click", async () => {
    status("upd-status", "Kontroluji…", true);
    try {
      const u = await api("POST", "api/update/check");
      showUpdate(u);
      status("upd-status", u.phase === "available" ? "Je dostupná verze " + u.available : "Máš nejnovější verzi", true);
    } catch (err) {
      status("upd-status", err.message, false);
      loadUpdate();
    }
  });
  $("upd-changelog").addEventListener("click", () => window.DL.showChangelog());

  // ---- přístupový klíč ----------------------------------------------------

  $("key-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if ($("k-new").value !== $("k-new2").value) {
      status("key-status", "Nové klíče se neshodují", false);
      return;
    }
    try {
      await api("POST", "api/auth/change-key", { current: $("k-current").value, new: $("k-new").value });
      $("key-form").reset();
      status("key-status", "Klíč změněn. Ostatní zařízení i doplňky se musí přihlásit novým klíčem.", true);
    } catch (err) {
      status("key-status", err.message, false);
    }
  });

  window.DL.requireLogin().then((user) => {
    if (!user) return;
    refreshHealth();
    loadGeneral();
    loadTargets();
    loadFastshare();
    loadAi();
    loadUpdate();
    api("GET", "api/extension")
      .then((ext) => {
        $("ext-version").textContent = ext.available ? ext.version : "není k dispozici";
        $("ext-download").hidden = !ext.available;
      })
      .catch(() => null);
  });
})();
