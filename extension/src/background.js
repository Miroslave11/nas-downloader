// Service worker: kontextové menu „Stáhnout na NAS“.

import { addUrls, api, collectFromTab, formatBytes, getConfig, normalizeServer, openPicker, transitions } from "./api.js";

const MENU_ROOT = "nasdl";
const MENU_TO = "nasdl-to";
const MENU_PAGE = "nasdl-page";
const MENU_PICK = "nasdl-pick";

async function buildMenus() {
  await chrome.contextMenus.removeAll();
  chrome.contextMenus.create({ id: MENU_ROOT, title: "Stáhnout na NAS", contexts: ["link"] });
  chrome.contextMenus.create({ id: MENU_PICK, title: "Najít odkazy ke stažení na NAS…", contexts: ["page", "selection"] });
  chrome.contextMenus.create({ id: MENU_PAGE, title: "Stáhnout tuto stránku na NAS", contexts: ["page"] });
  let targets;
  try {
    targets = (await api("GET", "/api/targets")).targets.filter((t) => t.available);
  } catch {
    return; // nenastaveno nebo server nedostupný – podmenu cílů se doplní později
  }
  if (targets.length < 2) return;
  chrome.contextMenus.create({ id: MENU_TO, title: "Stáhnout na NAS do…", contexts: ["link"] });
  for (const t of targets) {
    chrome.contextMenus.create({
      id: MENU_TO + ":" + t.id,
      parentId: MENU_TO,
      title: t.name + (t.is_default ? " (výchozí)" : ""),
      contexts: ["link"],
    });
  }
}

export async function notify(id, title, message) {
  await chrome.notifications.create(id, {
    type: "basic",
    iconUrl: chrome.runtime.getURL("icons/icon-128.png"),
    title,
    message,
  });
}

async function send(url, targetId) {
  try {
    const res = await addUrls([url], targetId);
    if (res.added.length) {
      const name = decodeURIComponent(url.split("/").pop() || url);
      await notify("added-" + res.added[0].id, "Přidáno do fronty na NAS", name);
    } else if (res.rejected.length) {
      await notify("rejected-" + Date.now(), "Odkaz nelze stáhnout", res.rejected[0].reason);
    }
  } catch (err) {
    await notify("error-" + Date.now(), "Nepodařilo se přidat na NAS", err.message);
  }
}

async function pickFromTab(tab) {
  try {
    const data = await collectFromTab(tab.id);
    if (!data.links.length) {
      await notify("pick-" + Date.now(), "Na stránce nejsou odkazy na Fastshare", data.title || "");
      return;
    }
    await openPicker(data);
  } catch (err) {
    await notify("pick-err-" + Date.now(), "Odkazy se nepodařilo načíst", err.message);
  }
}

chrome.contextMenus.onClicked.addListener((info, tab) => {
  const id = String(info.menuItemId);
  if (id === MENU_PICK && tab) { pickFromTab(tab); return; }
  if (id === MENU_ROOT && info.linkUrl) send(info.linkUrl, null);
  else if (id === MENU_PAGE && info.pageUrl) send(info.pageUrl, null);
  else if (id.startsWith(MENU_TO + ":") && info.linkUrl) send(info.linkUrl, parseInt(id.split(":")[1], 10));
});

chrome.runtime.onInstalled.addListener(async (details) => {
  await buildMenus();
  const cfg = await getConfig();
  if (details.reason === "install" || !cfg.server) chrome.runtime.openOptionsPage();
});
chrome.runtime.onStartup.addListener(buildMenus);
chrome.storage.onChanged.addListener((changes, area) => {
  if (area === "local" && (changes.server || changes.key)) buildMenus();
});
chrome.runtime.onMessage.addListener((msg) => {
  if (msg && msg.type === "rebuild-menus") buildMenus();
});

// ---- sledování fronty: odznak s počtem a upozornění na dokončení / chybu ----

const POLL_ALARM = "nasdl-poll";
const ACTIVE = ["downloading", "resolving", "queued"];

async function poll() {
  const cfg = await getConfig();
  if (!cfg.server || !cfg.key) {
    await chrome.action.setBadgeText({ text: "" });
    return;
  }
  let data;
  try {
    data = await api("GET", "/api/downloads", undefined, cfg);
  } catch {
    await chrome.action.setBadgeBackgroundColor({ color: "#9aa3b0" });
    await chrome.action.setBadgeText({ text: "!" });
    return;
  }
  const active = data.items.filter((d) => ACTIVE.includes(d.status)).length;
  await chrome.action.setBadgeBackgroundColor({ color: "#1d5fd1" });
  await chrome.action.setBadgeText({ text: active ? String(active) : "" });

  const { seen = null } = await chrome.storage.session.get("seen");
  const now = Object.fromEntries(data.items.map((d) => [d.id, d.status]));
  await chrome.storage.session.set({ seen: now });
  if (seen === null) return; // první kontrola po startu – jen si zapamatovat stav

  for (const d of transitions(seen, data.items, cfg.name)) {
    const name = d.filename || d.url;
    if (d.status === "completed" && cfg.notifyDone) {
      await notify("done-" + d.id, "Dokončeno: " + name, formatBytes(d.size_total) + " → " + d.target_name);
    } else if (d.status === "failed" && cfg.notifyError) {
      await notify("failed-" + d.id, "Chyba: " + name, d.error || "Stahování se nepovedlo");
    }
  }
}

chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === POLL_ALARM) poll();
});

async function ensureAlarm() {
  if (!(await chrome.alarms.get(POLL_ALARM))) {
    await chrome.alarms.create(POLL_ALARM, { periodInMinutes: 0.5 });
  }
  poll();
}
chrome.runtime.onInstalled.addListener(ensureAlarm);
chrome.runtime.onStartup.addListener(ensureAlarm);

chrome.notifications.onClicked.addListener(async (id) => {
  const cfg = await getConfig();
  if (cfg.server) chrome.tabs.create({ url: normalizeServer(cfg.server) + (id.startsWith("done-") || id.startsWith("failed-") ? "/historie.html" : "/") });
  chrome.notifications.clear(id);
});
