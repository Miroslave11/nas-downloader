import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

// theme.js z webu serveru (klasický skript) v izolovaném prostředí s náhradním prohlížečem
const SOURCE = readFileSync(new URL("../../src/downloader/web/theme.js", import.meta.url), "utf8");

function load({ stored = {}, dark = false } = {}) {
  const store = new Map(Object.entries(stored));
  const root = { dataset: {} };
  const window = {
    matchMedia: () => ({ matches: dark, addEventListener() {} }),
    addEventListener() {},
  };
  const ctx = vm.createContext({
    window,
    document: { documentElement: root },
    localStorage: {
      getItem: (k) => (store.has(k) ? store.get(k) : null),
      setItem: (k, v) => store.set(k, String(v)),
    },
  });
  vm.runInContext(SOURCE, ctx);
  return { theme: window.DL_THEME, root, store };
}

test("výchozí je Světlý, v tmavém systému Tmavý", () => {
  assert.equal(load().root.dataset.theme, "svetly");
  assert.equal(load({ dark: true }).root.dataset.theme, "tmavy");
});

test("Podle systému přepíná jen světlé vzhledy na jejich tmavou dvojici", () => {
  const { theme } = load();
  assert.equal(theme.resolve("sklo", true, true), "sklotm");
  assert.equal(theme.resolve("sklo", false, true), "sklo");
  assert.equal(theme.resolve("tmavy", true, false), "tmavy");
  assert.equal(theme.resolve("sklotm", true, true), "sklotm");
  assert.equal(theme.resolve("neznamy", true, false), "svetly");
});

test("uložená volba se použije a změna se hned projeví", () => {
  const { theme, root, store } = load({ stored: { "dl-theme": "sklo", "dl-theme-auto": "0" }, dark: true });
  assert.equal(root.dataset.theme, "sklo"); // automatika vypnutá
  theme.save("tmavy");
  assert.equal(root.dataset.theme, "tmavy");
  theme.save(undefined, true);
  assert.equal(store.get("dl-theme-auto"), "1");
  theme.save("sklo");
  assert.equal(root.dataset.theme, "sklotm");
});
