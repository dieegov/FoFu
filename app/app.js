"use strict";
const $ = (id) => document.getElementById(id),
  base = DEVICE.base;
const start = Date.now(),
  av = window.webapis && webapis.avplay;
async function api(op, data = {}, signal) {
  const r = await fetch(base + "/api", {
    signal,
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Device": DEVICE.key },
    body: JSON.stringify({ op, ...data }),
  });
  if (!r.ok) throw Error("host");
  return r.json();
}
function eventLog(event, ms = Date.now() - start) {
  api("event", { event, ms: Math.round(ms) }).catch(() => {});
}
window.addEventListener("error", (e) => {
  if (e.lineno) eventLog("exception", e.lineno);
});
let timer;
function toast(text, delay = 3200) {
  clearTimeout(timer);
  $("notice").textContent = text;
  $("notice").hidden = !text;
  if (text)
    timer = setTimeout(() => {
      $("notice").hidden = true;
    }, delay);
}
function el(tag, cls, text) {
  const x = document.createElement(tag);
  x.className = cls;
  if (text) x.textContent = text;
  return x;
}
const names = [
  tr("home"),
  tr("movies"),
  tr("shows"),
  tr("myNas"),
  tr("watchlist"),
  tr("search"),
];
let features = {};
let mode = "rail",
  tab = 0,
  nav = 0,
  y = 0,
  x = 0,
  rows = [],
  items = [],
  serial = 0,
  selected = null,
  artTimer,
  metaTimer,
  drawn = false;
const cache = new Map(),
  point = {};
let recent = [],
  lastArt = "",
  lastBack = 0;
function imageURL(s, hero) {
  return s ? base + "/img/" + (s[0] === "/" ? (hero ? "b" : "p") + s : s) : "";
}
function clock() {
  const d = new Date();
  $("clock").textContent =
    String(d.getHours()).padStart(2, "0") +
    ":" +
    String(d.getMinutes()).padStart(2, "0");
}
document.documentElement.lang = DEVICE.language;
$("text").textContent = tr("loadingCatalog");
$("searchTitle").textContent = tr("search");
$("query").placeholder = tr("searchPlaceholder");
$("searchInfo").textContent = tr("searchInstructions");
clock();
setInterval(clock, 30000);
function available(i) {
  return i === 3 ? features.jf : i === 4 ? features.watchlist : true;
}
function drawNav() {
  $("nav").textContent = "";
  names.forEach(
    (name, i) =>
      available(i) &&
      $("nav").appendChild(
        el(
          "span",
          mode === "nav" && nav === i ? "focus" : tab === i ? "current" : "",
          name,
        ),
      ),
  );
}
function rails(id, query, raw = false) {
  const type = id === 2 ? "tv" : "movie",
    r = [];
  function add(name, row, t = type) {
    r.push({ name, row, type: t, text: query });
  }
  if (id === 5) {
    add(tr("searchResults", { query }), "search");
    return r;
  }
  if (id === 3) {
    add(tr("inLibrary"), "library");
    return r;
  }
  if (id === 4) {
    add(tr("watchlist"), "list");
    return r;
  }
  if (!id && recent.length) add(tr("continueWatching"), "recent");
  add(tr(id === 2 ? "trendingShows" : "trendingMovies"), "trending");
  if (!id) {
    add(tr("trendingShows"), "trending", "tv");
    if (features.jf) add(tr("onNas"), "library");
  }
  add(tr("popular"), "discover");
  if (features.catalogs)
    for (const [name, provider] of [
      ["Netflix", "nfx"],
      ["Disney+", "dnp"],
      ["Prime Video", "amp"],
      ["Apple TV+", "atp"],
      ["HBO Max", "hbm"],
    ])
      add(name, provider);
  add(tr("actionAdventure"), id === 2 ? "10759" : "28");
  add(tr("scienceFiction"), id === 2 ? "10765" : "878");
  add(tr("animation"), "16");
  add(tr("comedy"), "35");
  add(tr("drama"), "18");
  return !id && !raw ? arranged(r, prefs) : r;
}
function getRail(row) {
  if (row.row === "recent") return Promise.resolve(recent);
  const k = JSON.stringify(row);
  if (cache.has(k)) return cache.get(k);
  const p = api("rail", row).catch((e) => {
    cache.delete(k);
    throw e;
  });
  if (cache.size > 24) cache.delete(cache.keys().next().value);
  cache.set(k, p);
  return p;
}
function openTab(id, query) {
  tab = id;
  nav = id;
  mode = "rail";
  rows = rails(id, query);
  y = 0;
  x = 0;
  drawNav();
  loadRail();
}
async function loadRail() {
  const seq = ++serial;
  const row = rows[y];
  items = [];
  selected = null;
  clearTimeout(artTimer);
  clearTimeout(metaTimer);
  $("row").textContent = row.name;
  $("next").textContent = rows[y + 1]?.name || "";
  $("count").textContent = "";
  $("cards").textContent = "";
  for (let i = 0; i < 7; i++)
    $("cards").appendChild(el("div", "card skeleton"));
  try {
    const result = await getRail(row);
    if (seq !== serial) return;
    items = result;
    x = Math.min(point[tab + ":" + y] || 0, Math.max(items.length - 1, 0));
    if (!items.length) {
      empty(tr("noTitles"));
      return;
    }
    drawCards();
    focusTitle();
    if (!drawn) {
      drawn = true;
      eventLog("ready");
    }
    setTimeout(() => {
      if (seq === serial && rows[y + 1]) getRail(rows[y + 1]).catch(() => {});
    }, 600);
  } catch {
    if (seq === serial) empty(tr("catalogLoadFailed"));
  }
}
function empty(t) {
  $("art").classList.toggle("skeleton", false);
  $("cards").textContent = "";
  $("cards").appendChild(el("p", "", t));
  $("title").textContent = rows[y].name;
  $("tag").textContent = "FoFu";
  $("text").textContent = "";
  $("meta").textContent = "";
  $("art").style.backgroundImage = "none";
  lastArt = "";
}
let cardStart = 0;
function drawCards() {
  cardStart = Math.max(0, Math.min(x - 3, items.length - 7));
  const cards = $("cards");
  cards.textContent = "";
  items.slice(cardStart, cardStart + 7).forEach((m, i) => {
    const c = el("div", "card");
    c.appendChild(el("span", "", m.title));
    if (m.poster) {
      const pic = new Image();
      c.classList.toggle("skeleton", true);
      pic.onerror = () => {
        c.classList.toggle("skeleton", false);
        pic.remove();
      };
      pic.onload = () => {
        c.classList.toggle("skeleton", false);
        if (!pic.parentNode) return;
        if (!window.firstPic) {
          window.firstPic = true;
          eventLog("image");
        }
      };
      pic.src = imageURL(m.poster, false);
      c.appendChild(pic);
    }
    if (m.duration) {
      const b = el("b", "");
      b.style.width = Math.min(100, (100 * m.position) / m.duration) + "%";
      c.appendChild(b);
    }
    cards.appendChild(c);
  });
  highlight();
}
function highlight() {
  Array.from($("cards").children).forEach((c, i) =>
    c.classList.toggle("focus", mode === "rail" && i + cardStart === x),
  );
}
function hero(m) {
  $("title").textContent = m.title;
  $("title").style.fontSize =
    m.title.length > 42 ? "49px" : m.title.length > 23 ? "61px" : "76px";
  const type = m.type === "tv" ? "show" : "movie";
  $("tag").textContent = tr(m.local ? type + "OnNas" : type);
  $("meta").textContent = [
    m.year,
    m.score ? "★ " + m.score : "",
    m.episode
      ? tr("episodeCode", { season: m.season, episode: m.episode })
      : "",
    m.position ? tr("resumeAt", { time: fmt(m.position) }) : "",
  ]
    .filter(Boolean)
    .join("    ·    ");
  $("text").textContent = m.desc || "";
}
function focusTitle() {
  const m = items[x];
  if (!m) return;
  selected = m;
  point[tab + ":" + y] = x;
  $("count").textContent = tr(
    m.type === "movie" ? "watchHint" : "episodesHint",
    { position: x + 1, total: items.length },
  );
  hero(m);
  clearTimeout(artTimer);
  clearTimeout(metaTimer);
  artTimer = setTimeout(() => {
    const src = imageURL(m.hero || m.poster, !!m.hero);
    if (src && src === lastArt) {
      $("art").classList.toggle("skeleton", false);
      return;
    }
    $("art").classList.toggle("skeleton", !!src);
    $("art").style.backgroundImage = "none";
    lastArt = "";
    if (!src) return;
    const pic = new Image();
    pic.onerror = () => {
      if (selected === m) $("art").classList.toggle("skeleton", false);
    };
    pic.onload = () => {
      if (selected !== m) return;
      $("art").classList.toggle("skeleton", false);
      $("art").style.backgroundImage = 'url("' + src + '")';
      lastArt = src;
    };
    pic.src = src;
  }, 150);
  if (m.poster?.startsWith("im/"))
    metaTimer = setTimeout(
      () =>
        api("detail", ref(m))
          .then((t) => {
            if (selected === m) hero(t);
          })
          .catch(() => {}),
      400,
    );
}
function move(n) {
  if (!items.length) return;
  const target = Math.min(items.length - 1, Math.max(0, x + n));
  if (x === target) return;
  x = target;
  if (x < cardStart || x >= cardStart + 7) drawCards();
  else highlight();
  focusTitle();
}
function ref(m) {
  return { type: m.type, id: m.id };
}
let options = [],
  oi = 0,
  depth = "",
  season = 0,
  episode = 0,
  detail = null,
  requestId = 0;
function panel(kind, title, list, idx = 0) {
  depth = kind;
  mode = "panel";
  $("panel").hidden = false;
  $("heading").textContent = title;
  $("eyebrow").textContent = selected.title.slice(0, 42);
  options = list;
  oi = Math.max(0, Math.min(idx, list.length - 1));
  renderOptions();
}
function renderOptions() {
  $("options").textContent = "";
  const first = Math.max(0, Math.min(oi - 2, options.length - 6));
  options.slice(first, first + 6).forEach((a, i) => {
    const row = el(
      "div",
      "option" + (i + first === oi ? " focus" : ""),
      a.name,
    );
    if (a.label) row.appendChild(el("small", "", a.label));
    $("options").appendChild(row);
  });
  $("hint").textContent = options.length
    ? tr("selectHint", { position: oi + 1, total: options.length })
    : tr("back");
}
function closePanel() {
  requestId++;
  mode = "rail";
  $("panel").hidden = true;
  highlight();
}
async function choose() {
  if (!selected) {
    loadRail();
    return;
  }
  const seq = ++requestId;
  detail = null;
  season = episode = 0;
  if (selected.type === "movie") {
    mode = "panel";
    depth = "detail";
    options = [];
    preload(selected, "preparing");
  } else panel("detail", tr("loading"), []);
  try {
    const data = await api("detail", ref(selected));
    if (seq !== requestId) return;
    detail = data;
    hero(detail);
    if (detail.type === "movie") sources();
    else if (rows[y]?.row === "recent" && detail.resume?.episode) {
      season = detail.resume.season;
      episode = detail.resume.episode;
      sources();
    } else seasons();
  } catch {
    if (seq === requestId) dismissPreload();
    if (seq === requestId)
      panel("detail", tr("titleUnavailable"), [
        { name: tr("tryAgain"), run: choose },
      ]);
  }
}
function seasons() {
  const list = detail.seasons.map((s) => ({
    name: tr("seasonNumber", { season: s }),
    run: () => episodes(s),
  }));
  const r = detail.resume;
  if (r?.episode)
    list.unshift({
      name: tr("resumeEpisode", { season: r.season, episode: r.episode }),
      label: fmt(r.position),
      run: () => {
        season = r.season;
        episode = r.episode;
        sources();
      },
    });
  panel(
    "seasons",
    tr(list.length ? "seasons" : "noSeasons"),
    list,
    season
      ? Math.max(0, detail.seasons.indexOf(season) + (r?.episode ? 1 : 0))
      : 0,
  );
}
async function episodes(s) {
  const seq = ++requestId;
  season = s;
  panel("episodes", tr("loadingEpisodes"), []);
  try {
    const all = await api("episodes", { ...ref(detail), season: s });
    if (seq !== requestId) return;
    panel(
      "episodes",
      tr("seasonNumber", { season: s }),
      all.map((e) => ({
        name: tr("episodeTitle", { number: e.num, name: e.name }),
        run: () => {
          episode = e.num;
          sources();
        },
      })),
      all.findIndex((e) => e.num === episode),
    );
  } catch {
    if (seq === requestId)
      panel("episodes", tr("loadFailed"), [
        { name: tr("tryAgain"), run: () => episodes(s) },
      ]);
  }
}
async function sources() {
  const seq = ++requestId;
  depth = "sources";
  mode = "panel";
  options = [];
  $("panel").hidden = true;
  preload(detail, "preparing");
  try {
    const list = await api("sources", { ...ref(detail), season, episode });
    if (seq !== requestId) return;
    if (!list.length) throw Error();
    choices = list;
    tried = [];
    const r = detail.resume;
    play(
      list[0],
      r && r.episode === episode && r.season === season ? r.position : 0,
    );
  } catch {
    if (seq !== requestId) return;
    toast("");
    dismissPreload();
    panel("sources", tr("noSources"), [{ name: tr("tryAgain"), run: sources }]);
  }
}
function search() {
  mode = "search";
  $("search").hidden = false;
  $("query").value = "";
  $("query").focus();
}
function finishSearch(cancel) {
  const text = $("query").value.trim();
  $("query").blur();
  $("search").hidden = true;
  if (text && !cancel) openTab(5, text);
  else {
    mode = "nav";
    nav = 5;
    drawNav();
  }
}
function back() {
  dismissPreload();
  if (overlay) {
    closeMenu();
    return;
  }
  toast("");
  if (mode === "player") {
    stop();
    return;
  }
  if (mode === "search") {
    finishSearch(true);
    return;
  }
  if (mode === "panel") {
    requestId++;
    if (depth === "sources" && episode) episodes(season);
    else if (depth === "episodes" && detail) seasons();
    else closePanel();
    return;
  }
  if (mode === "rail") {
    mode = "nav";
    nav = tab;
    highlight();
    drawNav();
    return;
  }
  if (tab !== 0) {
    openTab(0);
    return;
  }
  if (Date.now() - lastBack < 2300) {
    try {
      tizen.application.getCurrentApplication().exit();
    } catch {}
  } else {
    lastBack = Date.now();
    toast(tr("exitPrompt"), 2200);
  }
}
let run = 0,
  ticket = "",
  pos = 0,
  duration = 0,
  paused = false,
  ready = false,
  barTimer,
  subTimer,
  lastSaved = 0,
  control = 0;
function fmt(ms) {
  const total = Math.floor((ms || 0) / 1000),
    pad = (n) => String(n).padStart(2, "0");
  return (
    (total > 3599 ? Math.floor(total / 3600) + ":" : "") +
    pad(Math.floor(total / 60) % 60) +
    ":" +
    pad(total % 60)
  );
}
function progress() {
  if (ticket && pos > 0)
    api("progress", { key: ticket, pos, duration }).catch(() => {});
}
let choices = [],
  current = 0,
  tried = [],
  startup,
  target = null,
  overlay = false,
  loading;
let audioIdx = -1,
  textIdx = -1;
function hideBar() {
  clearTimeout(barTimer);
  $("playbar").hidden = true;
  $("subtitle").style.bottom = "94px";
  control = 0;
}
function bar() {
  $("commands").textContent = "";
  const buttons = [
    tr(paused ? "playButton" : "pauseButton"),
    tr("audio"),
    tr("subtitles"),
    tr("changeSource"),
    tr("restart"),
    tr("subtitleStyle"),
    tr("stats"),
  ];
  buttons.forEach((label, i) =>
    $("commands").appendChild(
      el("span", control === i + 1 ? "active" : "", label),
    ),
  );
  $("guide").textContent = tr(
    control ? "controlsHint" : paused ? "pausedHint" : "playingHint",
  );
  $("playbar").hidden = false;
  $("subtitle").style.bottom = "330px";
  refreshTime();
  clearTimeout(barTimer);
  if (!paused) barTimer = setTimeout(hideBar, control ? 8000 : 4300);
}
function tracks(kind) {
  return mediaTracks(kind);
}
function lang(t) {
  return trackLanguage(t);
}
const languageKeys = {
  slo: "slovak",
  slk: "slovak",
  sk: "slovak",
  cze: "czech",
  ces: "czech",
  cs: "czech",
  de: "german",
  ger: "german",
  deu: "german",
  ita: "italian",
  it: "italian",
  rus: "russian",
  ru: "russian",
  chi: "chinese",
  zho: "chinese",
  zh: "chinese",
  cmn: "chinese",
  kor: "korean",
  ko: "korean",
  pt: "portuguese",
  por: "portuguese",
  pob: "brazilianPortuguese",
  ptb: "brazilianPortuguese",
  "pt-br": "brazilianPortuguese",
  "pt-pt": "europeanPortuguese",
  "por-pt": "europeanPortuguese",
  ptp: "europeanPortuguese",
  "por-br": "brazilianPortuguese",
  en: "english",
  eng: "english",
  es: "spanish",
  spa: "spanish",
  ja: "japanese",
  jpn: "japanese",
  fr: "french",
  fre: "french",
  fra: "french",
};
function trackName(t) {
  const language = String(lang(t)).trim();
  const code = language.toLowerCase().replace(/_/g, "-");
  const key = languageKeys[code] || languageKeys[code.split("-")[0]];
  return typeof key === "string" ? tr(key) : language || tr("track");
}
function markSelected(name, active) {
  return active ? "✓   " + name : name;
}
function setTrack(kind, t, i) {
  if (t) av.setSelectTrack(kind, t.index);
  if (kind === "AUDIO") audioIdx = i;
  else {
    textIdx = i;
    $("subtitle").textContent = "";
    av.setSilentSubtitle(true);
  }
}
function preferredIndex(list, kind, pref) {
  const codes = list.map((t) =>
    String(lang(t)).trim().toLowerCase().replace(/_/g, "-"),
  );
  if (kind === "TEXT") pref = DEVICE.subtitles;
  if (pref === "off") return -1;
  if (pref === "pt-BR" || pref === "pt-PT") {
    const variant =
      pref === "pt-BR"
        ? /^(pob|ptb|pt-br|por-br|brazilian)(-|$)/
        : /^(pt-pt|por-pt|ptp|european portuguese)(-|$)/;
    const exact = codes.findIndex((c) => variant.test(c));
    return exact >= 0
      ? exact
      : codes.findIndex((c) => /^(pt|por|portuguese)$/.test(c));
  }
  const pattern = {
    en: /^(en|eng|english)(-|$)/,
    es: /^(es|spa|spanish|español)(-|$)/,
    ja: /^(ja|jpn|japanese|日本語)(-|$)/,
    "zh-CN": /^(zh|zho|chi|cmn|chinese|mandarin|中文)(-|$)/,
  }[pref];
  return pattern ? codes.findIndex((c) => pattern.test(c)) : -1;
}
function autoTracks() {
  try {
    av.setSilentSubtitle(true);
  } catch {}
  for (const kind of ["AUDIO", "TEXT"])
    try {
      const list = tracks(kind),
        i = preferredIndex(list, kind, detail.audioPref);
      if (i >= 0) setTrack(kind, list[i], i);
      else if (kind === "AUDIO")
        audioIdx = list.findIndex((t) =>
          av
            .getCurrentStreamInfo()
            .some((a) => a.type === kind && a.index === t.index),
        );
    } catch {}
}
function closeMenu() {
  overlay = false;
  mode = "player";
  $("panel").hidden = true;
  bar();
}
function picker(title, list, i) {
  clearTimeout(barTimer);
  overlay = true;
  panel("picker", title, list, i);
  $("hint").textContent = tr("pickerHint");
}
function trackMenu(kind) {
  const list = tracks(kind),
    audio = kind === "AUDIO",
    idx = audio ? audioIdx : textIdx;
  if (!list.length) {
    toast(tr(audio ? "noAudioTracks" : "noSubtitles"));
    return;
  }
  function apply(t, i) {
    try {
      setTrack(kind, t, i);
      closeMenu();
    } catch {
      toast(tr("trackUnavailable"));
    }
  }
  const rows = list.map((t, i) => ({
    name: markSelected(
      tr("trackOption", { track: trackName(t), number: i + 1 }),
      i === idx,
    ),
    run: () => apply(t, i),
  }));
  if (!audio)
    rows.unshift({
      name: markSelected(tr("subtitlesOff"), idx < 0),
      run: () => apply(null, -1),
    });
  picker(tr(audio ? "audio" : "subtitles"), rows, audio ? idx : idx + 1);
}
async function changeSource() {
  const id = run;
  toast(tr("refreshingSources"));
  try {
    const fresh = await api("sources", { ...ref(detail), season, episode });
    if (run !== id || mode !== "player" || !ready) return;
    if (!fresh.length) throw Error();
    toast("");
    const old = choices[current],
      idx = fresh.findIndex(
        (a) => a.name === old.name && a.label === old.label,
      );
    picker(
      tr("changeSource"),
      fresh.map((a, i) => ({
        ...a,
        name: markSelected(a.name, i === idx),
        run: () => {
          if (i === idx) {
            closeMenu();
            return;
          }
          progress();
          choices = fresh;
          tried = [];
          play(a, pos, true);
        },
      })),
      idx,
    );
  } catch {
    if (run === id) toast(tr("sourceRefreshFailed"));
  }
}
function playerKey(k) {
  if (!frameStarted && ready) $("preload").hidden = true;
  if (k === 413) {
    stop();
    return;
  }
  if (!ready) return;
  try {
    if (k === 37 || k === 39) {
      const dir = k === 39 ? 1 : -1;
      if (control) control = Math.max(1, Math.min(7, control + dir));
      else if (duration > 0) return beginScrub(dir);
    } else if (k === 38) control = 0;
    else if (k === 40) control = control || 1;
    else if (k === 13 && control === 2) return trackMenu("AUDIO");
    else if (k === 13 && control === 3) return trackMenu("TEXT");
    else if (k === 13 && control === 4) return changeSource();
    else if (k === 13 && control === 7) return openStats();
    else if (k === 13 && control === 6) return openSettings(true);
    else if (k === 13 && control === 5) {
      av.seekTo(0);
      control = 0;
    } else if ([13, 415, 19, 10252].includes(k)) {
      if (k === 415 || (paused && k !== 19)) {
        av.play();
        paused = false;
      } else {
        av.pause();
        clearTimeout(startup);
        paused = true;
        progress();
      }
    }
    bar();
  } catch {
    toast(tr("actionUnavailable"));
  }
}
let skipRanges = [],
  nextTimer,
  nextChoice;
function continueNext() {
  if (!nextChoice || mode !== "next") return;
  clearTimeout(nextTimer);
  season = nextChoice.season;
  episode = nextChoice.episode;
  nextChoice = null;
  resetAV();
  ready = false;
  ticket = "";
  $("player").hidden = true;
  $("app").hidden = false;
  sources();
}
async function completeVideo(id) {
  pos = duration;
  if (!episode || !prefs.autoplay || document.hidden) return stop();
  progress();
  ticket = "";
  ready = false;
  resetAV();
  mode = "next";
  toast(tr("loadingEpisodes"));
  try {
    const seasons = detail.seasons
      .filter((s) => s >= season)
      .sort((a, b) => a - b)
      .slice(0, 2);
    for (const number of seasons) {
      const list = await api("episodes", { ...ref(detail), season: number });
      if (id !== run || mode !== "next") return;
      const next = list.find((item) => number > season || item.num > episode);
      if (!next) continue;
      nextChoice = { season: number, episode: next.num };
      function count(seconds) {
        if (id !== run || mode !== "next") return;
        if (!seconds) return continueNext();
        toast(tr("nextEpisode", { seconds }), 2000);
        nextTimer = setTimeout(() => count(seconds - 1), 1000);
      }
      count(6);
      return;
    }
  } catch {}
  if (id === run && mode === "next") stop();
}
function resetAV() {
  resetPresentation();
  clearTimeout(nextTimer);
  nextChoice = null;
  skipRanges = [];
  $("preferences").hidden = true;
  $("subtitle").hidden = false;
  clearTimeout(startup);
  clearTimeout(subTimer);
  loading?.abort();
  overlay = false;
  $("panel").hidden = true;
  hideBar();
  $("subtitle").textContent = "";
  try {
    av.stop();
  } catch {}
  try {
    av.close();
  } catch {}
}
function stop(msg) {
  dismissPreload();
  run++;
  progress();
  resetAV();
  ticket = "";
  ready = false;
  $("player").hidden = true;
  $("app").hidden = false;
  toast(msg || "");
  if (episode) episodes(season);
  else closePanel();
  api("home")
    .then((h) => {
      recent = h.recent;
      features.recent = h.recent;
      cache.clear();
    })
    .catch(() => {});
}
async function play(source, offset = 0, manual = false) {
  if (!av) {
    dismissPreload();
    closePanel();
    toast(tr("avplayUnavailable"));
    return;
  }
  mode = "player";
  const id = ++run;
  resetAV();
  current = choices.indexOf(source);
  tried.push(current);
  ticket = "";
  pos = duration = lastSaved = 0;
  paused = ready = false;
  audioIdx = textIdx = -1;
  $("now").textContent = tr(episode ? "nowPlayingEpisode" : "nowPlayingMovie", {
    title: detail.title.slice(0, 48),
    season,
    episode,
  });
  $("player").hidden = false;
  preload(detail, "preparing");
  function fail() {
    if (run !== id) return;
    eventLog("failed");
    const remaining = choices.filter((x, i) => !tried.includes(i));
    const next =
      tried.length >= 2
        ? remaining.find((x) => x.name.includes("1080p")) || remaining[0]
        : remaining[0];
    const resumeAt = pos || offset;
    if (next && tried.length < 3) {
      play(next, resumeAt, manual);
      return;
    }
    stop();
    requestId++;
    panel("sources", tr("playbackFailed"), [
      { name: tr("tryAgain"), run: sources },
      ...remaining.map((a) => ({
        ...a,
        run: () => {
          tried = [];
          play(a, resumeAt, true);
        },
      })),
    ]);
  }
  try {
    loading =
      typeof AbortController === "function" ? new AbortController() : null;
    startup = setTimeout(fail, 22000);
    const result = await api("play", { key: source.key }, loading?.signal);
    if (id !== run) return;
    ticket = result.ticket;
    if (source.local && (prefs.skipIntro || prefs.skipCredits)) {
      api("segments", { key: ticket })
        .then((list) => {
          if (run === id)
            skipRanges = list.filter((r) =>
              r.type === "Intro" ? prefs.skipIntro : prefs.skipCredits,
            );
        })
        .catch(() => {});
    }
    eventLog("prepare");
    av.open(base + "/video/" + ticket);
    av.setDisplayRect(0, 0, 1920, 1080);
    av.setListener({
      onerror: fail,
      onstreamcompleted: () => {
        if (run === id) {
          completeVideo(id);
        }
      },
      onbufferingstart: () => buffering(id, 0),
      onbufferingprogress: (n) => buffering(id, n),
      onbufferingcomplete: () => buffering(id, 100),
      onsubtitlechange: (ms, str) => {
        if (run !== id || textIdx < 0) return;
        $("subtitle").textContent = str.replace(/<[^>]*>/g, "");
        clearTimeout(subTimer);
        subTimer = setTimeout(() => {
          $("subtitle").textContent = "";
        }, ms);
      },
      oncurrentplaytime: (n) => {
        if (run !== id || !ready) return;
        if (n > 0) {
          clearTimeout(startup);
          firstPicture(id);
        }
        pos = n;
        const segment = skipRanges.find((r) => n >= r.start && n < r.end - 500);
        if (segment) {
          skipRanges = skipRanges.filter((r) => r !== segment);
          try {
            av.seekTo(Math.min(segment.end, duration - 400));
          } catch {
            toast(tr("seekFailed"));
          }
        }
        if (!$("playbar").hidden) refreshTime();
        if (Math.abs(pos - lastSaved) >= 15000) {
          lastSaved = pos;
          progress();
        }
      },
    });
    av.prepareAsync(() => {
      if (id !== run) return;
      try {
        duration = av.getDuration();
        $("app").hidden = true;
        try {
          av.setDisplayMethod("PLAYER_DISPLAY_MODE_LETTER_BOX");
        } catch {}
        if (offset > 0 && offset < duration - 5000) {
          try {
            av.seekTo(offset);
          } catch {}
        }
        let mismatch = false;
        try {
          const list = tracks("AUDIO");
          mismatch =
            list.length > 0 &&
            list.every((t) => lang(t) && !/^und|unknown/i.test(lang(t))) &&
            preferredIndex(list, "AUDIO", detail.audioPref) < 0;
        } catch {}
        if (mismatch && !manual && tried.length < Math.min(3, choices.length)) {
          const next = choices.find((a, i) => !tried.includes(i));
          if (next) {
            play(next, offset);
            return;
          }
        }
        av.play();
        ready = true;
        toast("");
        eventLog("playing");
        autoTracks();
        if (prefs.offset) syncSubtitle(prefs.offset);
        if (mismatch)
          toast(
            tr("audioUnavailable", {
              language: languageNames[detail.audioPref] || detail.audioPref,
            }),
            4500,
          );
      } catch {
        fail();
      }
    }, fail);
  } catch {
    fail();
  }
}
let lastKey = 0;
document.addEventListener("keydown", (e) => {
  const k = e.keyCode;
  if (mode === "search") {
    if (k === 13 || k === 65376) {
      e.preventDefault();
      finishSearch(false);
    } else if ([10009, 65385, 27].includes(k)) {
      e.preventDefault();
      back();
    }
    return;
  }
  if (![13, 37, 38, 39, 40, 10009, 27, 415, 19, 413, 10252].includes(k)) return;
  e.preventDefault();
  if (e.repeat && (Date.now() - lastKey < 95 || k === 13 || k === 10009))
    return;
  lastKey = Date.now();
  if (mode === "setup") return setupKey(k);
  if (target !== null) return scrubKey(k, e.repeat);
  if (statsOpen) {
    if ([13, 27, 10009, 38, 40].includes(k)) {
      closeStats();
      return;
    }
    if (k === 413) {
      stop();
      return;
    }
    playerKey(k);
    hideBar();
    return;
  }
  if (mode === "settings") return settingsKey(k);
  if (mode === "next") {
    if (k === 13) continueNext();
    else if ([27, 10009, 413].includes(k)) stop();
    return;
  }
  if (k === 10009 || k === 27) {
    back();
    return;
  }
  if (mode === "player") {
    playerKey(k);
    return;
  }
  if (mode === "panel") {
    if (overlay && k === 413) {
      stop();
      return;
    }
    if (k === 13) {
      options[oi]?.run();
      return;
    }
    if (k === 38 || k === 40) {
      oi = Math.max(0, Math.min(options.length - 1, oi + (k === 38 ? -1 : 1)));
      renderOptions();
    }
    return;
  }
  if (mode === "nav") {
    if (nav === 6 && (k === 13 || k === 40)) return openSettings();
    if (k === 37 || k === 39) {
      do {
        nav = (nav + names.length + (k === 37 ? -1 : 1)) % names.length;
      } while (!available(nav));
      drawNav();
    }
    if (k === 13) {
      if (nav === 5) search();
      else openTab(nav);
    }
    if (k === 40) {
      if (nav === 5) search();
      else if (nav !== tab) openTab(nav);
      else {
        mode = "rail";
        drawNav();
        highlight();
      }
    }
    return;
  }
  if (k === 13) choose();
  if (k === 37 && x === 0) {
    mode = "nav";
    nav = tab;
    highlight();
    drawNav();
    return;
  }
  if (k === 37 || k === 39) move(k === 37 ? -1 : 1);
  if (k === 38 && y === 0) {
    mode = "nav";
    nav = tab;
    highlight();
    drawNav();
  } else if (k === 38 || (k === 40 && y < rows.length - 1)) {
    y += k === 38 ? -1 : 1;
    loadRail();
  }
});
document.addEventListener("visibilitychange", () => {
  if (document.hidden && mode === "next") stop();
  if (document.hidden && mode === "settings" && page === "pair") endPage();
  if (
    document.hidden &&
    (mode === "player" || overlay || (mode === "settings" && quick)) &&
    ready &&
    !paused
  )
    playerKey(19);
});
try {
  for (const key of ["MediaPlay", "MediaPause", "MediaPlayPause", "MediaStop"])
    tizen.tvinputdevice.registerKey(key);
} catch {}
async function boot() {
  try {
    eventLog("boot");
    const home = await api("home");
    installPreferences(home);
    openTab(0);
    if (firstRun()) guideSetup();
    else if (home.configured === false) openSettings();
  } catch {
    $("text").textContent = tr("reconnecting");
    setTimeout(boot, 5000);
  }
}
boot();
