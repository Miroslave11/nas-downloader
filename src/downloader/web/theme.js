"use strict";

// Vzhled stránky. Načítá se v <head> před styly, aby stránka neproblikla jiným vzhledem.
// Volba platí v tomto prohlížeči (localStorage) – každý v domácnosti si zvolí svůj.
(function () {
  const THEMES = ["svetly", "tmavy", "sklo", "sklotm"];
  const LABELS = { svetly: "Světlý", tmavy: "Tmavý", sklo: "Sklo", sklotm: "Tmavé sklo" };
  // „Podle systému“: světlý vzhled se v tmavém režimu systému přepne na svou tmavou dvojici
  const DARK_PAIR = { svetly: "tmavy", sklo: "sklotm" };
  const KEY = "dl-theme";
  const AUTO_KEY = "dl-theme-auto";

  function resolve(choice, auto, prefersDark) {
    const theme = THEMES.includes(choice) ? choice : "svetly";
    return auto && prefersDark && DARK_PAIR[theme] ? DARK_PAIR[theme] : theme;
  }

  function read() {
    try {
      return {
        theme: localStorage.getItem(KEY) || "svetly",
        auto: localStorage.getItem(AUTO_KEY) !== "0",
      };
    } catch {
      return { theme: "svetly", auto: true }; // soukromý režim apod.
    }
  }

  const mq = typeof window.matchMedia === "function"
    ? window.matchMedia("(prefers-color-scheme: dark)")
    : null;

  function apply() {
    const s = read();
    document.documentElement.dataset.theme = resolve(s.theme, s.auto, Boolean(mq && mq.matches));
  }

  function save(theme, auto) {
    try {
      if (theme !== undefined) localStorage.setItem(KEY, theme);
      if (auto !== undefined) localStorage.setItem(AUTO_KEY, auto ? "1" : "0");
    } catch {
      /* uložit nejde – vzhled platí aspoň do zavření stránky */
    }
    apply();
  }

  apply();
  if (mq && typeof mq.addEventListener === "function") mq.addEventListener("change", apply);
  // změna v jiné kartě téhož prohlížeče
  window.addEventListener("storage", (ev) => {
    if (ev.key === KEY || ev.key === AUTO_KEY) apply();
  });

  window.DL_THEME = { THEMES, LABELS, resolve, read, save, apply };
})();
