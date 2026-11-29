import assert from "node:assert/strict";
import { test } from "node:test";

import { audioText, detailsTitle, plural, selectedUrls } from "../src/pick-format.js";

test("štítek zvuku: stereo / prostorový", () => {
  assert.equal(audioText({ audio: null, surround: false }), null);
  assert.equal(audioText({ audio: "stereo", surround: false }), "stereo");
  assert.equal(audioText({ audio: "mono", surround: false }), "mono");
  assert.equal(audioText({ audio: "5.1", surround: true }), "prostorový 5.1");
  assert.equal(audioText({ audio: "Dolby Digital", surround: true }), "prostorový Dolby Digital");
  assert.equal(audioText({ audio: "prostorový", surround: true }), "prostorový zvuk");
  assert.equal(audioText({ audio: "4 kanálů", surround: true }), "prostorový 4 kanálů");
});

test("české tvary počtu", () => {
  assert.equal(plural(1, "komentář", "komentáře", "komentářů"), "1 komentář");
  assert.equal(plural(3, "komentář", "komentáře", "komentářů"), "3 komentáře");
  assert.equal(plural(5, "komentář", "komentáře", "komentářů"), "5 komentářů");
});

test("bublina s technickými údaji", () => {
  const title = detailsTitle({
    resolution: "1920×1080", duration: "1:02:03", video_codec: "HEVC",
    audio_codec: "AAC", channels: 6, layout: "5.1(side)", audio_tracks: 2, tracks: null,
  });
  assert.equal(
    title,
    "Rozlišení 1920×1080 · délka 1:02:03 · video HEVC · zvuk AAC · 6 kanálů (5.1(side)) · 2 zvukové stopy",
  );
  assert.equal(detailsTitle({ audio_tracks: 0 }), "");
});

test("vybrané adresy podle id z rozboru, ne podle pořadí odkazů na stránce", () => {
  // stránka měla před soubory i odkazy jako logout.php – server je zahodil a id čísluje znovu
  const groups = [
    { items: [
      { id: "0", url: "https://fastshare.cloud/1/dil-1-1080p.mkv" },
      { id: "1", url: "https://fastshare.cloud/2/dil-1-720p.mp4" },
    ] },
    { items: [{ id: "2", url: "https://fastshare.cloud/3/dil-2-1080p.mkv" }] },
  ];
  assert.deepEqual(selectedUrls(groups, new Set(["2", "0"])), [
    "https://fastshare.cloud/3/dil-2-1080p.mkv",
    "https://fastshare.cloud/1/dil-1-1080p.mkv",
  ]);
  assert.deepEqual(selectedUrls(groups, ["9"]), []);
});

test("duplicitní adresa se pošle jen jednou", () => {
  const groups = [{ items: [
    { id: "0", url: "https://fastshare.cloud/1/a.mkv" },
    { id: "1", url: "https://fastshare.cloud/1/a.mkv" },
  ] }];
  assert.deepEqual(selectedUrls(groups, ["0", "1"]), ["https://fastshare.cloud/1/a.mkv"]);
});
