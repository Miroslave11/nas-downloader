import { DEFAULTS, api, getConfig, normalizeServer, originPattern } from "./api.js";

const $ = (id) => document.getElementById(id);

function readForm() {
  return {
    server: $("server").value.trim(),
    key: $("key").value,
    name: $("name").value.trim(),
    notifyDone: $("notifyDone").checked,
    notifyError: $("notifyError").checked,
  };
}

function setStatus(id, text, ok) {
  const s = $(id);
  s.textContent = text;
  s.className = "status " + (ok ? "status--ok" : "status--err");
}

/** Doplněk smí mluvit jen se serverem, který uživatel zadal (oprávnění pro jeho adresu). */
async function ensurePermission(server) {
  const origins = [originPattern(server)];
  if (await chrome.permissions.contains({ origins })) return true;
  return chrome.permissions.request({ origins });
}

async function test(cfg) {
  let server;
  try {
    server = normalizeServer(cfg.server);
  } catch {
    throw new Error("Neplatná adresa serveru");
  }
  if (!(await ensurePermission(server))) throw new Error("Bez povolení přístupu k serveru doplněk nefunguje");
  const health = await api("GET", "/api/health", undefined, { ...cfg, server });
  await api("GET", "/api/targets", undefined, { ...cfg, server }); // ověří klíč
  return health.version;
}

$("test").addEventListener("click", async () => {
  setStatus("test-result", "Zkouším…", true);
  try {
    const v = await test(readForm());
    setStatus("test-result", "Spojení OK · server " + v, true);
  } catch (err) {
    setStatus("test-result", err.message, false);
  }
});

$("form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const cfg = readForm();
  try {
    cfg.server = normalizeServer(cfg.server);
    const v = await test(cfg);
    await chrome.storage.local.set(cfg);
    $("server").value = cfg.server;
    chrome.runtime.sendMessage({ type: "rebuild-menus" }).catch(() => null);
    setStatus("save-result", "Uloženo · server " + v + ". Teď můžeš pravým tlačítkem na odkaz zvolit „Stáhnout na NAS“.", true);
  } catch (err) {
    setStatus("save-result", "Neuloženo: " + err.message, false);
  }
});

(async function init() {
  const cfg = await getConfig();
  for (const k of Object.keys(DEFAULTS)) {
    const input = $(k);
    if (input.type === "checkbox") input.checked = !!cfg[k];
    else input.value = cfg[k] || "";
  }
})();
