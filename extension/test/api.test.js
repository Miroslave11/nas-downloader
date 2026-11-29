import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { compareVersions, formatBytes, normalizeServer, originPattern, transitions } from "../src/api.js";

test("normalizeServer doplní http a ořízne cestu", () => {
  assert.equal(normalizeServer("nas.local:8080"), "http://nas.local:8080");
  assert.equal(normalizeServer(" http://nas.local:8080/fronta?x=1 "), "http://nas.local:8080");
  assert.equal(normalizeServer("https://nas.example.com"), "https://nas.example.com");
  assert.equal(normalizeServer(""), "");
  assert.throws(() => normalizeServer("http://"));
});

test("originPattern pro oprávnění", () => {
  assert.equal(originPattern("nas.local:8080"), "http://nas.local:8080/*");
});

test("formatBytes česky", () => {
  assert.equal(formatBytes(512), "512 B");
  assert.equal(formatBytes(48_300_000), "48,3 MB");
  assert.equal(formatBytes(null), "?");
});

test("verze v manifestu odpovídá package.json", () => {
  const manifest = JSON.parse(readFileSync(new URL("../manifest.json", import.meta.url)));
  const pkg = JSON.parse(readFileSync(new URL("../package.json", import.meta.url)));
  assert.equal(manifest.version, pkg.version);
});

test("compareVersions", () => {
  assert.ok(compareVersions("1.10.0", "1.9.3") > 0);
  assert.ok(compareVersions("0.9.0", "0.9.1") < 0);
  assert.equal(compareVersions("1.0", "1.0.0"), 0);
});

test("transitions hlásí jen moje změny na hotovo / chybu", () => {
  const prev = { 1: "downloading", 2: "downloading", 3: "queued", 4: "downloading" };
  const items = [
    { id: 1, status: "completed", user: "Petr" },
    { id: 2, status: "failed", user: "Jana" },
    { id: 3, status: "downloading", user: "Petr" },
    { id: 4, status: "completed", user: "Petr" },
    { id: 5, status: "completed", user: "Petr" },
  ];
  assert.deepEqual(transitions(prev, items, "Petr").map((d) => d.id), [1, 4]);
  assert.deepEqual(transitions(prev, items, "").map((d) => d.id), [1, 2, 4]);
});
