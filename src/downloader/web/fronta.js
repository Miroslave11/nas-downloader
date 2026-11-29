"use strict";

(function () {
  const { $, el, iconButton, api, banner, refreshHealth, formatBytes, formatEta, nf1 } = window.DL;

  const STATUS = {
    downloading: ["Stahuje se", "info"],
    resolving: ["Připravuje se", "info"],
    paused: ["Pozastaveno", "neutral"],
    queued: ["Ve frontě", "neutral"],
    failed: ["Chyba", "err"],
    completed: ["Hotovo", "ok"],
    canceled: ["Zrušeno", "neutral"],
  };

  // Tlačítka podle stavu: [akce, popisek, ikona, text na tlačítku]
  const ACTIONS = {
    downloading: [["pause", "Pozastavit", "pause"], ["cancel", "Zrušit stahování", "x"]],
    resolving: [["pause", "Pozastavit", "pause"], ["cancel", "Zrušit stahování", "x"]],
    queued: [["pause", "Pozastavit", "pause"], ["cancel", "Zrušit stahování", "x"]],
    paused: [["resume", "Pokračovat", "play"], ["cancel", "Zrušit stahování", "x"]],
    failed: [["retry", "Zkusit znovu", "retry", true], ["remove", "Odebrat ze seznamu", "trash"]],
    canceled: [["retry", "Stáhnout znovu", "retry", true], ["remove", "Odebrat ze seznamu", "trash"]],
    completed: [["file", "Do tohoto PC", "download", true], ["remove", "Odebrat ze seznamu (soubor zůstane)", "trash"]],
  };

  const rows = new Map();
  let filterMine = false;
  let currentUser = null;
  let lastData = null;

  // ---- akce ---------------------------------------------------------------

  function showActionError(msg) {
    const box = $("action-error");
    box.textContent = msg;
    box.hidden = !msg;
    if (msg) setTimeout(() => { box.hidden = true; }, 6000);
  }

  async function call(method, url) {
    try {
      render(await api(method, url));
      showActionError("");
    } catch (err) {
      showActionError("Akce se nepovedla: " + err.message);
    }
  }

  function doAction(d, action) {
    if (action === "file") {
      const a = el("a");
      a.href = "api/downloads/" + d.id + "/file";
      a.download = d.filename || "";
      document.body.append(a);
      a.click();
      a.remove();
      return;
    }
    if (action === "cancel" && d.size_done > 0 &&
        !confirm("Zrušit stahování „" + (d.filename || d.url) + "“?\nRozstahovaná část se smaže.")) {
      return;
    }
    if (action === "remove") return call("DELETE", "api/downloads/" + d.id);
    return call("POST", "api/downloads/" + d.id + "/" + action);
  }

  // ---- vykreslení (podle id, aby tlačítka nemizela pod kurzorem) ----------

  function structureKey(d) {
    return [d.status, d.filename, d.error, d.host_label, d.target_name, d.user].join("|");
  }

  function buildRow(d) {
    const [label, tone] = STATUS[d.status] || [d.status, "neutral"];
    const li = el("li", "item item--" + d.status);
    const head = el("div", "item__head");
    head.append(el("span", "pill pill--" + tone, label));
    head.append(el("span", "item__name", d.filename || d.url));
    const meta = [d.host_label, d.user, d.target_name].filter(Boolean).join(" · ");
    head.append(el("span", "item__meta", meta));

    const actions = el("div", "item__actions");
    for (const [action, title, ic, withText] of ACTIONS[d.status] || []) {
      actions.append(iconButton(ic, title, () => doAction((rows.get(d.id) || {}).d || d, action), {
        text: withText ? title : false,
        primary: action === "file",
        label: title + ": " + (d.filename || d.url),
      }));
    }
    head.append(actions);
    li.append(head);

    const refs = {};
    if (["downloading", "resolving", "paused", "queued"].includes(d.status)) {
      const row = el("div", "item__progress");
      const bar = el("div", "bar");
      refs.fill = el("div", "bar__fill" + (d.status === "downloading" ? "" : " bar__fill--idle"));
      bar.append(refs.fill);
      refs.pct = el("span", "item__pct");
      refs.size = el("span", "item__stat");
      refs.speed = el("span", "item__stat");
      refs.eta = el("span", "item__stat");
      row.append(bar, refs.pct, refs.size, refs.speed, refs.eta);
      li.append(row);
      refs.row = row;
    }
    if (d.error) {
      li.append(el("div", "item__note item__note--" + (d.status === "failed" ? "err" : "warn"), d.error));
    } else if (d.status === "completed") {
      li.append(el("div", "item__note item__note--ok", "Staženo " + formatBytes(d.size_total)));
    } else if (d.status === "queued" && !d.size_done) {
      li.append(el("div", "item__note", "Čeká na volné místo ve frontě"));
    }
    return { li, refs, key: structureKey(d) };
  }

  function updateProgress(r, d) {
    if (!r.refs.row) return;
    r.refs.row.hidden = !(d.size_done > 0 || d.status === "downloading");
    r.refs.fill.style.width = (d.progress ?? 0) + "%";
    r.refs.pct.textContent = d.progress !== null ? nf1.format(d.progress) + " %" : "";
    r.refs.size.textContent = formatBytes(d.size_done) + " z " + formatBytes(d.size_total);
    r.refs.speed.textContent = d.speed ? formatBytes(d.speed) + "/s" : "";
    r.refs.eta.textContent = formatEta(d.eta_seconds);
  }

  function render(data) {
    lastData = data;
    const list = $("queue");
    const items = filterMine && currentUser ? data.items.filter((d) => d.user === currentUser) : data.items;
    const seen = new Set();
    let prev = null;
    for (const d of items) {
      seen.add(d.id);
      let r = rows.get(d.id);
      const key = structureKey(d);
      if (!r || r.key !== key) {
        const fresh = buildRow(d);
        if (r) r.li.replaceWith(fresh.li);
        r = fresh;
        rows.set(d.id, r);
      }
      r.d = d;
      updateProgress(r, d);
      const expected = prev ? prev.nextSibling : list.firstChild;
      if (expected !== r.li) list.insertBefore(r.li, expected);
      prev = r.li;
    }
    for (const [id, r] of rows) {
      if (!seen.has(id)) { r.li.remove(); rows.delete(id); }
    }
    $("queue-empty").hidden = items.length > 0;
    $("queue-empty").textContent = data.items.length && !items.length
      ? "Nemáš žádná vlastní stahování." : "Fronta je prázdná. Vlož odkaz nahoře.";
    // „1 z 3“ se četlo jako „jeden ze tří souborů“ – limit souběžných stahování píšeme zvlášť
    let summary = data.active ? "Stahuje se " + data.active : "Nic se nestahuje";
    const waiting = data.items.filter((d) => d.status === "queued").length;
    if (waiting) summary += " · čeká " + waiting;
    summary += " · najednou nejvýš " + data.max_concurrent;
    if (data.total_speed) summary += " · celkem " + formatBytes(data.total_speed) + "/s";
    $("queue-summary").textContent = summary;
    $("pause-all").disabled = !data.items.some((d) => ["downloading", "resolving", "queued"].includes(d.status));
    $("resume-all").disabled = !data.items.some((d) => d.status === "paused");
    window.DL.setActiveCount(data.items);
    banner("");
  }

  // ---- cíle uložení --------------------------------------------------------

  async function loadTargets() {
    const select = $("target");
    try {
      const data = await api("GET", "api/targets");
      const current = select.value;
      select.replaceChildren();
      for (const t of data.targets) {
        const o = el("option", null, t.name + (t.is_default ? " (výchozí)" : "") + (t.available ? "" : " – nedostupné"));
        o.value = String(t.id);
        o.disabled = !t.available;
        if (current ? String(t.id) === current : t.is_default) o.selected = true;
        select.append(o);
      }
      if (!data.targets.length) {
        select.append(el("option", null, "Žádný cíl – nastav ho v Nastavení"));
      }
    } catch { /* banner zobrazí connectEvents */ }
  }

  // ---- živé aktualizace (SSE, záložně dotazování) --------------------------

  async function poll() {
    try {
      render(await api("GET", "api/downloads"));
    } catch (err) {
      banner(err.status === 404
        ? "Server běží ve starší verzi než tato stránka. Restartuj server (zavři staré okno spouštěče a spusť ho znovu)."
        : "Spojení se serverem se přerušilo (" + err.message + "). Zkouším znovu…");
    }
  }

  function connectEvents() {
    if (!("EventSource" in window)) {
      setInterval(poll, 1000);
      return;
    }
    const es = new EventSource("api/events");
    es.addEventListener("downloads", (ev) => render(JSON.parse(ev.data)));
    es.addEventListener("error", () => poll());
  }

  // ---- přidání odkazů ------------------------------------------------------

  $("add-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const urls = $("urls").value.split(/\r?\n/).map((s) => s.trim()).filter(Boolean);
    if (!urls.length) return;
    const btn = $("add-btn"), out = $("add-result");
    btn.disabled = true;
    out.replaceChildren();
    const targetId = parseInt($("target").value, 10);
    try {
      const data = await api("POST", "api/downloads", {
        urls,
        target_id: Number.isFinite(targetId) ? targetId : null,
      });
      if (data.added.length) {
        out.append(el("p", "add-result__ok", "Přidáno do fronty: " + data.added.length));
        $("urls").value = "";
      }
      for (const r of data.rejected) out.append(el("p", "add-result__err", r.url + " – " + r.reason));
      poll();
    } catch (err) {
      out.append(el("p", "add-result__err", "Nepodařilo se přidat: " + err.message));
    } finally {
      btn.disabled = false;
    }
  });

  $("urls").addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) $("add-form").requestSubmit();
  });
  $("pause-all").addEventListener("click", () => call("POST", "api/downloads/pause-all"));
  $("resume-all").addEventListener("click", () => call("POST", "api/downloads/resume-all"));

  const mine = $("only-mine");
  if (mine) {
    mine.addEventListener("change", () => {
      filterMine = mine.checked;
      if (lastData) render(lastData);
    });
  }
  window.addEventListener("dl-user", (ev) => {
    currentUser = ev.detail;
    $("only-mine-wrap").hidden = !currentUser;
    if (lastData) render(lastData);
  });

  window.DL.requireLogin().then((user) => {
    if (!user) return;
    refreshHealth();
    loadTargets();
    poll();
    connectEvents();
  });
  setInterval(refreshHealth, 30000);
  setInterval(loadTargets, 30000);
})();
