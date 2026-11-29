import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

// collect.js je klasický skript pro vložení do stránky – načte se do izolovaného kontextu
const ctx = vm.createContext({});
vm.runInContext(readFileSync(new URL("../src/collect.js", import.meta.url), "utf8"), ctx);
// výsledek převedeme do našeho kontextu (pole z vm mají jiný prototyp)
const collectFromParts = (...args) => JSON.parse(JSON.stringify(ctx.collectFromParts(...args)));

test("vezme jen odkazy na Fastshare, obecný text nahradí kartou", () => {
  const anchors = [
    { href: "https://fastshare.cz/1001/serial-s01e01.mkv", text: "Seriál S01E01 1080p", card: "" },
    { href: "https://fastshare.cz/1002/serial-s01e02.mkv", text: "Stáhnout", card: "Seriál S01E02 4K – Stáhnout" },
    { href: "https://example.com/soubor.zip", text: "Jiný hosting", card: "" },
    { href: "https://fastshare.cz/1001/serial-s01e01.mkv", text: "", card: "" },
  ];
  const out = collectFromParts(anchors, "");
  assert.deepEqual(out.map((l) => l.url), [
    "https://fastshare.cz/1001/serial-s01e01.mkv",
    "https://fastshare.cz/1002/serial-s01e02.mkv",
  ]);
  assert.equal(out[0].text, "Seriál S01E01 1080p");
  assert.equal(out[1].text, "Seriál S01E02 4K – Stáhnout");
});

test("karta s náhledem: náhled bez textu + název se spojí, rozlišení je v kontextu", () => {
  const card = "HD 01:19:14 1440x1080 1.3GB Ukázkový seriál S02E04 Konec velké šance mkv";
  const anchors = [
    { href: "https://fastshare.cz/2004/ukazkovy-serial-s02e04.mkv", text: "", card },
    { href: "https://www.fastshare.cz/2004/ukazkovy-serial-s02e04.mkv", text: "Ukázkový seriál S02E04 Konec velké šance mkv", card },
  ];
  const out = collectFromParts(anchors, "");
  assert.equal(out.length, 1);
  assert.equal(out[0].text, "Ukázkový seriál S02E04 Konec velké šance mkv");
  assert.match(out[0].context, /1440x1080/);
});

test("najde adresy zapsané jen jako text", () => {
  const body = "Díl 3 1080p: https://fastshare.cz/1003/dil-3.mkv.\nNic\nhttps://www.fastshare.cz/1004/x (4K)";
  const out = collectFromParts([], body);
  assert.deepEqual(out.map((l) => l.url), [
    "https://fastshare.cz/1003/dil-3.mkv",
    "https://www.fastshare.cz/1004/x",
  ]);
  assert.equal(out[0].context, "Díl 3 1080p:");
  assert.equal(out[0].text, "Díl 3 1080p:");
});
