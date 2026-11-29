"use strict";

(function () {
  const { $, el, api } = window.DL;
  const RECENT = "dl_recent_names";

  function nextUrl() {
    const n = new URLSearchParams(location.search).get("next") || "./";
    // jen relativní adresy v rámci aplikace (žádné přesměrování jinam)
    return /^[a-z0-9_./-]*(\?[^#]*)?$/i.test(n) && !n.startsWith("//") ? n : "./";
  }

  function remember(name) {
    const list = [name, ...recentNames().filter((n) => n !== name)].slice(0, 5);
    localStorage.setItem(RECENT, JSON.stringify(list));
  }

  function recentNames() {
    try {
      const v = JSON.parse(localStorage.getItem(RECENT) || "[]");
      return Array.isArray(v) ? v.filter((x) => typeof x === "string") : [];
    } catch {
      return [];
    }
  }

  function showRecent() {
    const names = recentNames();
    if (!names.length) return;
    $("l-name").value = names[0];
    const box = $("recent");
    for (const n of names) {
      const b = el("button", "chip", n);
      b.type = "button";
      b.addEventListener("click", () => { $("l-name").value = n; $("l-key").focus(); });
      box.append(b);
    }
    box.hidden = false;
  }

  async function init() {
    let st;
    try {
      st = await api("GET", "api/auth/status");
    } catch (err) {
      $("login").hidden = false;
      $("login-error").textContent = "Server neodpovídá: " + err.message;
      return;
    }
    if (st.authenticated) {
      location.replace(nextUrl());
      return;
    }
    if (!st.configured) {
      $("setup").hidden = false;
      $("s-key").focus();
    } else {
      $("login").hidden = false;
      showRecent();
      $("l-key").focus();
    }
  }

  $("setup-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const key = $("s-key").value, name = $("s-name").value.trim();
    if (key !== $("s-key2").value) {
      $("setup-error").textContent = "Klíče se neshodují";
      return;
    }
    try {
      await api("POST", "api/auth/setup", { key, name });
      remember(name);
      location.replace(nextUrl());
    } catch (err) {
      $("setup-error").textContent = err.message;
    }
  });

  $("login-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const name = $("l-name").value.trim();
    try {
      await api("POST", "api/auth/login", { key: $("l-key").value, name });
      remember(name);
      location.replace(nextUrl());
    } catch (err) {
      $("login-error").textContent = err.message;
      $("l-key").select();
    }
  });

  init();
})();
