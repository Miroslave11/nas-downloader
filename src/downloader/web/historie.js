"use strict";

(function () {
  const { $, el, iconButton, api, refreshHealth, formatBytes, formatDate } = window.DL;

  const STATUS = {
    completed: ["Hotovo", "ok"],
    failed: ["Chyba", "err"],
    canceled: ["Zrušeno", "neutral"],
  };

  const state = { q: "", user: "", status: "all", page: 1 };
  let usersLoaded = "";

  function showError(msg) {
    const box = $("action-error");
    box.textContent = msg;
    box.hidden = !msg;
  }

  function downloadToPc(d) {
    const a = el("a");
    a.href = "api/downloads/" + d.id + "/file";
    a.download = d.filename || "";
    document.body.append(a);
    a.click();
    a.remove();
  }

  async function redownload(d) {
    try {
      await api("POST", "api/history/" + d.id + "/redownload");
      showError("");
      location.href = "./";
    } catch (err) {
      showError("Nepodařilo se přidat: " + err.message);
    }
  }

  async function removeRecord(d) {
    if (!confirm("Odebrat záznam „" + (d.filename || d.url) + "“ z historie?\nStažený soubor na NAS zůstane.")) return;
    try {
      await api("DELETE", "api/downloads/" + d.id);
      load();
    } catch (err) {
      showError("Nepodařilo se odebrat: " + err.message);
    }
  }

  function renderRow(d) {
    const tr = el("tr");
    const [label, tone] = STATUS[d.status] || [d.status, "neutral"];
    tr.append(el("td", "nowrap", formatDate(d.finished_at || d.created_at)));
    const st = el("td");
    st.append(el("span", "pill pill--" + tone, label));
    tr.append(st);
    const name = el("td", "table__name");
    name.append(el("div", "item__name", d.filename || d.url));
    if (d.error) name.append(el("div", "item__note item__note--err", d.error));
    tr.append(name);
    tr.append(el("td", "nowrap", d.status === "completed" ? formatBytes(d.size_total) : "–"));
    tr.append(el("td", null, d.user || "–"));
    tr.append(el("td", "nowrap", d.target_name));
    const act = el("td", "table__actions");
    const box = el("div", "item__actions");
    const title = d.filename || d.url;
    if (d.status === "completed") {
      box.append(iconButton("download", "Do PC", () => downloadToPc(d), { text: true, label: "Do PC: " + title }));
    }
    box.append(iconButton("retry", "Znovu stáhnout", () => redownload(d), { label: "Znovu stáhnout: " + title }));
    box.append(iconButton("trash", "Odebrat záznam (soubor zůstane)", () => removeRecord(d), { label: "Odebrat záznam: " + title }));
    act.append(box);
    tr.append(act);
    return tr;
  }

  function renderPager(data) {
    const from = data.total ? (data.page - 1) * data.per_page + 1 : 0;
    const to = Math.min(data.page * data.per_page, data.total);
    $("pager-info").textContent = "Zobrazeno " + from + "–" + to + " z " + data.total +
      " · odebrání záznamu soubor nesmaže";
    const box = $("pager");
    box.replaceChildren();
    if (data.pages <= 1) return;
    const btn = (label, page, aria, current) => {
      const b = el("button", "page-btn" + (current ? " page-btn--current" : ""), label);
      b.type = "button";
      b.setAttribute("aria-label", aria);
      if (current) b.setAttribute("aria-current", "page");
      b.disabled = page < 1 || page > data.pages;
      b.addEventListener("click", () => { state.page = page; load(); });
      return b;
    };
    box.append(btn("‹", data.page - 1, "Předchozí strana"));
    const start = Math.max(1, Math.min(data.page - 2, data.pages - 4));
    for (let p = start; p <= Math.min(data.pages, start + 4); p++) {
      box.append(btn(String(p), p, "Strana " + p, p === data.page));
    }
    box.append(btn("›", data.page + 1, "Další strana"));
  }

  function renderUsers(users) {
    const key = users.join("|");
    if (key === usersLoaded) return;
    usersLoaded = key;
    const sel = $("f-user");
    const current = sel.value;
    sel.replaceChildren(el("option", null, "Všichni"));
    sel.firstChild.value = "";
    for (const u of users) {
      const o = el("option", null, u);
      o.value = u;
      if (u === current) o.selected = true;
      sel.append(o);
    }
  }

  async function load() {
    const params = new URLSearchParams({ page: String(state.page), status: state.status });
    if (state.q) params.set("q", state.q);
    if (state.user) params.set("user", state.user);
    try {
      const data = await api("GET", "api/history?" + params.toString());
      $("rows").replaceChildren(...data.items.map(renderRow));
      $("empty").hidden = data.items.length > 0;
      renderPager(data);
      renderUsers(data.users);
      showError("");
    } catch (err) {
      showError("Historii se nepodařilo načíst: " + err.message);
    }
  }

  let timer = null;
  $("q").addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(() => { state.q = $("q").value.trim(); state.page = 1; load(); }, 300);
  });
  $("f-user").addEventListener("change", () => { state.user = $("f-user").value; state.page = 1; load(); });
  $("f-status").addEventListener("change", () => { state.status = $("f-status").value; state.page = 1; load(); });
  $("filters").addEventListener("submit", (ev) => ev.preventDefault());

  window.DL.requireLogin().then((user) => {
    if (!user) return;
    refreshHealth();
    load();
  });
})();
