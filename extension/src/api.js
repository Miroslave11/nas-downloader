// Komunikace se serverem NAS Downloader. Sdílené popupem, nastavením i service workerem.

export const DEFAULTS = {
  server: "",
  key: "",
  name: "",
  notifyDone: true,
  notifyError: true,
};

export async function getConfig() {
  const stored = await chrome.storage.local.get(Object.keys(DEFAULTS));
  return { ...DEFAULTS, ...stored };
}

export function normalizeServer(raw) {
  let s = String(raw || "").trim();
  if (!s) return "";
  if (!/^https?:\/\//i.test(s)) s = "http://" + s;
  const u = new URL(s);
  return u.origin; // jen schéma, adresa a port
}

export function originPattern(server) {
  return normalizeServer(server) + "/*";
}

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

/** Volání API s klíčem doplňku. `cfg` lze předat (např. při testu spojení v nastavení). */
export async function api(method, path, body, cfg) {
  const c = cfg || (await getConfig());
  if (!c.server) throw new ApiError("Doplněk není nastavený – otevři jeho Nastavení", 0);
  const headers = { Authorization: "Bearer " + c.key };
  if (c.name) headers["X-User-Name"] = encodeURIComponent(c.name);
  const opts = { method, headers };
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(normalizeServer(c.server) + path, opts);
  } catch {
    throw new ApiError("Server neodpovídá – je NAS zapnutý a adresa správná?", 0);
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    let msg = (data && typeof data.detail === "string") ? data.detail : "HTTP " + res.status;
    if (res.status === 401) msg = "Nesprávný přístupový klíč";
    throw new ApiError(msg, res.status);
  }
  return data;
}

export async function addUrls(urls, targetId) {
  return api("POST", "/api/downloads", { urls, target_id: targetId || null });
}

export function formatBytes(n) {
  if (n === null || n === undefined) return "?";
  const units = ["B", "kB", "MB", "GB", "TB"];
  let i = 0;
  while (n >= 1000 && i < units.length - 1) { n /= 1000; i++; }
  return (i === 0 ? Math.round(n) : n.toFixed(1).replace(".", ",")) + " " + units[i];
}

/** Porovná verze „1.2.3“: záporné = a je starší, 0 = stejné, kladné = a je novější. */
export function compareVersions(a, b) {
  const pa = String(a).split(".").map((x) => parseInt(x, 10) || 0);
  const pb = String(b).split(".").map((x) => parseInt(x, 10) || 0);
  for (let i = 0; i < Math.max(pa.length, pb.length); i++) {
    const d = (pa[i] || 0) - (pb[i] || 0);
    if (d) return d;
  }
  return 0;
}

/** Položky, u kterých se od minule změnil stav na hotovo / chyba (pro upozornění). */
export function transitions(previous, items, userName) {
  const events = [];
  for (const d of items) {
    const before = previous[d.id];
    if (before === undefined || before === d.status) continue;
    if (userName && d.user && d.user !== userName) continue; // jen moje stahování
    if (d.status === "completed" || d.status === "failed") events.push(d);
  }
  return events;
}

/** Spustí sběr odkazů v kartě (jen po kliknutí uživatele – oprávnění activeTab). */
export async function collectFromTab(tabId) {
  const [res] = await chrome.scripting.executeScript({ target: { tabId }, files: ["src/collect.js"] });
  return res && res.result ? res.result : { title: "", url: "", links: [] };
}

/** Uloží nasbírané odkazy a otevře okno výběru v nové kartě. */
export async function openPicker(data) {
  const key = "pick-" + Date.now();
  await chrome.storage.session.set({ [key]: data });
  await chrome.tabs.create({ url: chrome.runtime.getURL("src/vyber.html?k=" + key) });
}
