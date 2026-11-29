import { addUrls, api, collectFromTab, compareVersions, formatBytes, getConfig, normalizeServer, openPicker } from "./api.js";

const $ = (id) => document.getElementById(id);

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

function setConn(ok, text) {
  $("conn").className = "conn " + (ok ? "conn--ok" : "conn--err");
  $("conn-text").textContent = text;
}

function result(text, ok) {
  $("result").textContent = text;
  $("result").className = "status " + (ok ? "status--ok" : "status--err");
}

async function loadTargets() {
  const { targets } = await api("GET", "/api/targets");
  const sel = $("target");
  sel.replaceChildren();
  for (const t of targets) {
    const o = el("option", null, t.name + (t.available ? "" : " – nedostupné"));
    o.value = String(t.id);
    o.disabled = !t.available;
    o.selected = t.is_default;
    sel.append(o);
  }
}

const LABELS = {
  downloading: null, resolving: "připravuje se", queued: "ve frontě",
  paused: "pozastaveno", failed: "chyba",
};

async function loadQueue() {
  const data = await api("GET", "/api/downloads");
  const active = data.items.filter((d) => d.status in LABELS).slice(0, 6);
  const list = $("queue");
  list.replaceChildren();
  for (const d of active) {
    const li = el("li", "q");
    const top = el("div", "q__top");
    top.append(el("span", "q__name", d.filename || d.url));
    const info = LABELS[d.status] ?? ((d.progress ?? 0).toFixed(0) + " % · " + formatBytes(d.speed || 0) + "/s");
    top.append(el("span", "q__info" + (d.status === "failed" ? " q__info--err" : ""), info));
    li.append(top);
    const bar = el("div", "bar");
    const fill = el("div", "bar__fill");
    fill.style.width = (d.progress ?? 0) + "%";
    bar.append(fill);
    li.append(bar);
    list.append(li);
  }
  if (!active.length) list.append(el("li", "q q--empty", "Nic se právě nestahuje."));
}

async function add(urls) {
  if (!urls.length) return;
  result("Odesílám…", true);
  try {
    const targetId = parseInt($("target").value, 10) || null;
    const res = await addUrls(urls, targetId);
    const parts = [];
    if (res.added.length) parts.push("Přidáno: " + res.added.length);
    for (const r of res.rejected) parts.push(r.reason);
    result(parts.join(" · "), res.added.length > 0);
    if (res.added.length) $("urls").value = "";
    loadQueue();
  } catch (err) {
    result(err.message, false);
  }
}

$("this-page").addEventListener("click", async () => {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (tab && tab.url && /^https?:/i.test(tab.url)) add([tab.url]);
  else result("Tuto stránku nelze stáhnout", false);
});
$("add-btn").addEventListener("click", () => add($("urls").value.split(/\r?\n/).map((s) => s.trim()).filter(Boolean)));
$("urls").addEventListener("keydown", (ev) => {
  if (ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) $("add-btn").click();
});
for (const id of ["open-options", "open-options-setup"]) {
  $(id).addEventListener("click", (ev) => { ev.preventDefault(); chrome.runtime.openOptionsPage(); });
}
$("open-app").addEventListener("click", async (ev) => {
  ev.preventDefault();
  const cfg = await getConfig();
  if (cfg.server) chrome.tabs.create({ url: normalizeServer(cfg.server) + "/" });
});

let collected = null;

async function prepareLinks() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab || !/^https?:/i.test(tab.url || "")) {
    $("pick").textContent = "Odkazy na stránce: nelze číst";
    return;
  }
  try {
    collected = await collectFromTab(tab.id);
    const n = collected.links.length;
    $("pick").textContent = n ? "Odkazy na stránce (" + n + ")" : "Na stránce nejsou odkazy na Fastshare";
    $("pick").disabled = n === 0;
  } catch {
    $("pick").textContent = "Odkazy na stránce: nelze číst";
  }
}

$("pick").addEventListener("click", async () => {
  if (collected && collected.links.length) {
    await openPicker(collected);
    window.close();
  }
});

async function checkUpdate(cfg) {
  const ext = await api("GET", "/api/extension");
  const mine = chrome.runtime.getManifest().version;
  if (!ext.available || compareVersions(ext.version, mine) <= 0) return;
  const box = $("update");
  box.replaceChildren(el("span", null, "Je nová verze doplňku " + ext.version + " (máš " + mine + ")"));
  const a = el("a", null, "Stáhnout");
  a.href = normalizeServer(cfg.server) + "/api/extension/download";
  a.target = "_blank";
  box.append(a);
  box.hidden = false;
}

(async function init() {
  const cfg = await getConfig();
  if (!cfg.server || !cfg.key) {
    $("setup").hidden = false;
    $("add").hidden = true;
    setConn(false, "nenastaveno");
    return;
  }
  try {
    const h = await api("GET", "/api/health");
    await loadTargets();
    setConn(true, "připojeno · v" + h.version);
    await loadQueue();
    setInterval(() => loadQueue().catch(() => null), 2000);
    checkUpdate(cfg).catch(() => null);
    prepareLinks();
  } catch (err) {
    setConn(false, err.status === 401 ? "špatný klíč" : "nedostupné");
    result(err.message, false);
  }
})();
