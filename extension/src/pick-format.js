// Texty štítků a bublin v okně výběru (čisté funkce, testované v node).

/** „prostorový 5.1“, „stereo“, „mono“… (null = neznámé). */
export function audioText(item) {
  if (!item.audio) return null;
  if (!item.surround) return item.audio === "stereo" || item.audio === "mono" ? item.audio : "zvuk " + item.audio;
  return item.audio === "prostorový" ? "prostorový zvuk" : "prostorový " + item.audio;
}

export function plural(n, one, few, many) {
  return n + " " + (n === 1 ? one : n >= 2 && n <= 4 ? few : many);
}

/** Bublina s technickými údaji ze stránky souboru. */
export function detailsTitle(d) {
  const parts = [];
  if (d.resolution) parts.push("Rozlišení " + d.resolution);
  if (d.duration) parts.push("délka " + d.duration);
  if (d.video_codec) parts.push("video " + d.video_codec);
  if (d.audio_codec || d.channels) {
    let a = "zvuk " + (d.audio_codec || "");
    if (d.channels) a += " · " + plural(d.channels, "kanál", "kanály", "kanálů");
    if (d.layout) a += " (" + d.layout + ")";
    parts.push(a.replace("  ", " "));
  }
  if (d.audio_tracks > 1) parts.push(plural(d.audio_tracks, "zvuková stopa", "zvukové stopy", "zvukových stop"));
  if (d.tracks) parts.push(d.tracks);
  return parts.join(" · ");
}

/**
 * Adresy vybraných položek. Bere `url` přímo z rozboru serveru: id položky je pořadí
 * jen mezi odkazy na Fastshare (server ostatní odkazy stránky zahodí), takže neodpovídá
 * pořadí v seznamu odkazů, který doplněk sesbíral.
 */
export function selectedUrls(groups, ids) {
  const byId = new Map();
  for (const g of groups) for (const i of g.items) byId.set(String(i.id), i.url);
  const urls = [];
  for (const id of ids) {
    const url = byId.get(String(id));
    if (url && !urls.includes(url)) urls.push(url);
  }
  return urls;
}
