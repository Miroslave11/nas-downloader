// Okno výběru hromadných odkazů: skupiny, předvýběr, cíl, „Stáhnout vybrané“.
import { addUrls, api, getConfig, normalizeServer } from "./api.js";
import { audioText, detailsTitle, plural, selectedUrls } from "./pick-format.js";

const $ = (id) => document.getElementById(id);
const selected = new Set();
let page = null;
let result = null;
let touched = false; // uživatel změnil výběr → AI mu ho nepřepíše

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined && text !== null) e.textContent = text;
  return e;
}

function status(text, ok) {
  $("status").textContent = text;
  $("status").className = "status" + (ok === false ? " status--err" : "");
  $("status").hidden = !text;
}

const QUALITY = { 2160: "4K", 1440: "1440p", 1080: "1080p", 720: "720p", 576: "576p", 480: "SD" };
const LANG = { dabing: "dabing", titulky: "titulky", cz: "CZ", sk: "SK", en: "EN" };

function tag(text, tone) {
  return el("span", "tag tag--" + (tone || "neutral"), text);
}

function updateCounts() {
  const n = selected.size;
  $("download").textContent = "Stáhnout vybrané (" + n + ")";
  $("download").disabled = n === 0 || !$("target").value;
  const total = result ? result.groups.reduce((s, g) => s + g.items.length, 0) : 0;
  $("summary").textContent = "Vybráno " + n + " z " + total;
  for (const box of document.querySelectorAll("[data-group]")) {
    const ids = box.dataset.ids.split(",");
    const chosen = ids.filter((id) => selected.has(id)).length;
    const cb = box.querySelector(".group__check");
    cb.checked = chosen === ids.length && ids.length > 0;
    cb.indeterminate = chosen > 0 && chosen < ids.length;
  }
}

function renderItem(item) {
  const row = el("label", "pick" + (item.preselect ? "" : " pick--muted"));
  const cb = el("input");
  cb.type = "checkbox";
  cb.checked = selected.has(item.id);
  cb.addEventListener("change", () => {
    touched = true;
    if (cb.checked) selected.add(item.id); else selected.delete(item.id);
    updateCounts();
  });
  row.append(cb);
  if (item.episode !== null) row.append(el("span", "pick__ep", "Díl " + item.episode));
  row.append(el("span", "pick__label", item.label));
  const d = item.details;
  if (d) row.title = detailsTitle(d);
  const tags = el("span", "pick__tags");
  if (item.quality) {
    const q = QUALITY[item.quality] || item.quality + "p";
    const t = tag(item.resolution ? q + " · " + item.resolution : q, item.quality >= 2160 ? "info" : "neutral");
    tags.append(t);
  }
  const audio = audioText(item);
  if (audio) tags.append(tag(audio, item.surround ? "info" : "neutral"));
  for (const l of item.lang) tags.append(tag(LANG[l] || l));
  if (item.size_text) tags.append(tag(item.size_text));
  if (d && d.score !== null && d.score !== undefined) {
    tags.append(tag("hodnocení " + (d.score > 0 ? "+" : "") + d.score, d.score > 0 ? "ok" : d.score < 0 ? "warn" : "neutral"));
  }
  if (d && d.comments) tags.append(tag(plural(d.comments, "komentář", "komentáře", "komentářů")));
  if (item.reason) {
    const tone = item.preselect ? "ok" : item.already ? "info" : "warn";
    tags.append(tag(item.reason, tone));
  }
  row.append(tags);
  const open = el("a", "pick__open", "↗");
  open.href = item.page_url || item.url;
  open.target = "_blank";
  open.rel = "noopener noreferrer";
  open.title = "Otevřít stránku souboru na Fastshare (komentáře, hodnocení)";
  open.setAttribute("aria-label", "Otevřít stránku: " + item.label);
  open.addEventListener("click", (e) => e.stopPropagation()); // nepřepínat zaškrtnutí
  row.append(open);
  return row;
}

function renderGroups() {
  const box = $("groups");
  box.replaceChildren();
  for (const g of result.groups) {
    const sec = el("section", "group");
    sec.dataset.group = g.key;
    sec.dataset.ids = g.items.map((i) => i.id).join(",");
    const head = el("label", "group__head");
    const cb = el("input", "group__check");
    cb.type = "checkbox";
    cb.addEventListener("change", () => {
      touched = true;
      for (const i of g.items) {
        if (cb.checked) selected.add(i.id); else selected.delete(i.id);
      }
      renderGroups();
      updateCounts();
    });
    head.append(cb, el("span", "group__title", g.title));
    head.append(el("span", "small", g.kind === "serie" ? g.items.length + " odkazů" : g.items.length > 1 ? g.items.length + " verze" : "film / soubor"));
    sec.append(head);
    for (const item of g.items) sec.append(renderItem(item));
    box.append(sec);
  }
}

function recommended() {
  selected.clear();
  for (const g of result.groups) for (const i of g.items) if (i.preselect) selected.add(i.id);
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

$("select-recommended").addEventListener("click", () => { touched = false; recommended(); renderGroups(); updateCounts(); });
$("select-none").addEventListener("click", () => { touched = true; selected.clear(); renderGroups(); updateCounts(); });

function aiBar(text, error) {
  const bar = $("ai-bar");
  bar.textContent = text;
  bar.className = "ai-bar" + (error ? " ai-bar--err" : "");
  bar.hidden = !text;
}

function detailsBar(text, error) {
  const bar = $("details-bar");
  bar.textContent = text;
  bar.className = "ai-bar" + (error ? " ai-bar--err" : "");
  bar.hidden = !text;
}

/** Načte ze stránek souborů zvuk, rozlišení, hodnocení a komentáře a přepočítá výběr. */
async function loadDetails(body) {
  if (result.with_details >= result.total) return; // vše už je v mezipaměti serveru
  detailsBar("Načítám zvuk a podrobnosti ze stránek souborů (" + result.total + ")… výběr můžeš upravovat už teď");
  try {
    const data = await api("POST", "/api/links/details", body);
    result = data;
    if (!touched) recommended();
    renderGroups();
    updateCounts();
    $("source").textContent = "Seřazeno pravidly + údaje ze stránek souborů";
    const fail = data.details.failed + data.details.skipped;
    detailsBar(fail ? "Podrobnosti se nepodařilo načíst u " + fail + " souborů." : "", fail > 0);
  } catch (err) {
    detailsBar("Podrobnosti ze stránek souborů se nenačetly: " + err.message, true);
  }
}

async function refineWithAi(body) {
  aiBar("Zpřesňuji pomocí AI… (obvykle 5–15 s, výběr můžeš upravovat už teď)");
  try {
    const ai = await api("POST", "/api/links/refine", body);
    result = ai;
    if (!touched) recommended();
    renderGroups();
    updateCounts();
    $("source").textContent = "Seřazeno AI (" + ai.seconds + " s)";
    aiBar("");
  } catch (err) {
    aiBar("AI teď nepomohla: " + err.message + " Zůstává seřazení pravidly.", true);
  }
}
$("target").addEventListener("change", updateCounts);
$("download").addEventListener("click", async () => {
  $("download").disabled = true;
  try {
    const res = await addUrls(selectedUrls(result.groups, selected), parseInt($("target").value, 10));
    const cfg = await getConfig();
    selected.clear();
    renderGroups();
    updateCounts();
    status("Přidáno do fronty na NAS: " + res.added.length +
      (res.rejected.length ? " · nepřidáno: " + res.rejected.length : "") + ". ", true);
    $("status").className = "status status--ok";
    const a = el("a", null, "Otevřít Downloader");
    a.href = normalizeServer(cfg.server) + "/";
    a.target = "_blank";
    $("status").append(a);
  } catch (err) {
    status("Nepodařilo se přidat: " + err.message, false);
    updateCounts();
  }
});

(async function init() {
  const key = new URLSearchParams(location.search).get("k");
  const stored = key ? await chrome.storage.session.get(key) : {};
  page = stored[key];
  if (!page || !page.links || !page.links.length) {
    status("Žádné odkazy k výběru. Otevři okno znovu z doplňku na stránce s odkazy na Fastshare.", false);
    return;
  }
  $("page-title").textContent = page.title || page.url;
  document.title = "Výběr odkazů – " + (page.title || "NAS Downloader");
  const body = {
    page_title: page.title, page_url: page.url,
    links: page.links.map((l) => ({ url: l.url, text: l.text, context: l.context || null })),
  };
  try {
    await loadTargets();
    result = await api("POST", "/api/links/analyze", body);
  } catch (err) {
    status(err.message, false);
    return;
  }
  if (!result.groups.length) {
    status("Na stránce nejsou odkazy na Fastshare.", false);
    return;
  }
  status("");
  $("source").textContent = "Seřazeno pravidly";
  $("tools").hidden = false;
  $("foot").hidden = false;
  recommended();
  renderGroups();
  updateCounts();
  await loadDetails(body); // AI pak dostane i skutečné rozlišení a zvuk
  if (result.ai_enabled) refineWithAi(body);
})();
