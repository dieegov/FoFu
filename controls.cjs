const vm = require("node:vm"),
  fs = require("node:fs"),
  assert = require("node:assert/strict");
const language = process.env.LANG_TEST || "pt-BR";
const loadMessages = (locale) =>
  JSON.parse(fs.readFileSync(`locales/${locale}.json`, "utf8"));
const messages = loadMessages(language);
class Elem {
  constructor() {
    this.children = [];
    this.style = {};
    this.classList = { toggle: () => {} };
  }
  set textContent(v) {
    this.children = [];
    this.content = v;
  }
  get textContent() {
    return this.content;
  }
  appendChild(c) {
    this.children.push(c);
  }
  focus() {}
  blur() {}
}
const nodes = {},
  events = {},
  calls = [];
const document = {
  documentElement: {},
  getElementById: (id) => (nodes[id] ??= new Elem()),
  createElement: () => new Elem(),
  addEventListener: (k, v) => (events[k] = v),
};
const defaults = {
  quality: "auto",
  language,
  fontSize: 44,
  subtitles: "pt-BR",
  order: [],
  hidden: [],
  offset: 0,
  autoplay: true,
};
let savedPrefs = { ...defaults };
const options = {
  quality: ["auto", "4K", "1080p"],
  language: fs
    .readdirSync("locales")
    .filter((name) => name.endsWith(".json"))
    .map((name) => name.slice(0, -5))
    .sort(),
  fontSize: [36, 44, 52],
  subtitles: ["pt-BR", "en", "off"],
};
let listener;
const av = {
  getCurrentStreamInfo: () => [
    {
      type: "VIDEO",
      extra_info: { Width: 1920, Height: 1080, fourCC: "H264" },
    },
  ],
  open: () => {},
  setDisplayRect: () => {},
  setListener: (e) => (listener = e),
  prepareAsync: (f) => f(),
  getDuration: () => 600000,
  setSilentSubtitle() {},
  setSelectTrack() {},
  getTotalTrackInfo: () => [
    { type: "AUDIO", index: 1, extra_info: "{}" },
    { type: "TEXT", index: 2, extra_info: "{}" },
  ],
  play() {},
  pause() {},
  close() {},
  stop() {},
  seekTo() {},
};
const c = {
  document,
  window: { addEventListener() {}, webapis: { avplay: av } },
  webapis: { avplay: av },
  localStorage: { getItem: () => true },
  DEVICE: {
    key: "mock",
    base: "http://localhost",
    language,
    messages,
    subtitles: "pt-BR",
  },
  Image: Elem,
  setTimeout: () => 0,
  setInterval: () => 0,
  clearInterval() {},
  clearTimeout() {},
  fetch: async (u, o) => {
    const a = JSON.parse(o.body);
    calls.push(a);
    if (a.op === "save") savedPrefs = a.values;
    if (a.key === "bad") throw Error("startup");
    return {
      ok: true,
      json: async () =>
        ({
          home: {
            profile: "QA",
            profileId: "one",
            recent: [],
            prefs: savedPrefs,
            defaults,
            options,
            messages: loadMessages(savedPrefs.language),
          },
          save: {
            prefs: savedPrefs,
            messages: loadMessages(savedPrefs.language),
          },
          diagnostics: {
            jellyfin: "connected",
            catalog: "connected",
            torbox: "notSet",
          },
          pair: { qr: "data:image/png;base64,QA" },
          rail: Array.from({ length: 18 }, (_, i) => ({
            title: "item " + i,
            id: i + 1,
            type: a.type,
          })),
          detail: {
            id: a.id,
            title: "Film",
            audioPref: "en",
            type: a.type,
            seasons: [1, 2],
          },
          episodes: [
            { num: 1, name: "Pilot" },
            { num: 2, name: "Second" },
          ],
          sources: [
            { key: "bad", name: "4K", label: "a" },
            { key: "test", name: "4K", label: "b" },
            { key: "hd", name: "1080p", label: "c" },
          ],
          play: { ticket: "ticket" },
          mediaInfo: {
            provider: "TorBox",
            info: {
              range: "HDR10",
              width: 3840,
              height: 2160,
              text: [{ lang: "cze" }],
            },
          },
          progress: {},
        })[a.op],
    };
  },
};
vm.runInNewContext(
  fs.readFileSync("app/locale.js", "utf8") +
    "\n" +
    fs.readFileSync("app/preferences.js", "utf8") +
    "\n" +
    fs.readFileSync("app/setup.js", "utf8") +
    "\n" +
    fs.readFileSync("app/playback.js", "utf8") +
    "\n" +
    fs.readFileSync("app/app.js", "utf8"),
  c,
);
const tick = () => new Promise((r) => setImmediate(r));
async function keys(...ks) {
  for (const keyCode of ks) {
    events.keydown({ keyCode, preventDefault() {} });
    await tick();
  }
}
(async () => {
  await tick();
  assert.equal(document.documentElement.lang, language);
  assert.equal(nodes.query.placeholder, messages.searchPlaceholder);

  const storage = new Map();
  c.localStorage = {
    getItem: (k) => storage.get(k),
    setItem: (k, v) => storage.set(k, v),
  };
  assert(c.firstRun());
  c.guideSetup();
  await keys(13, 13);
  assert.equal(nodes.prefList.children[0].className, "qr");
  await keys(10009);
  assert.equal(nodes.setup.hidden, false);
  await keys(13, 39, 10009, 10009, 10009);
  assert.equal(savedPrefs.quality, "auto");
  assert(!c.firstRun());
  c.guideSetup();
  await keys(13, 39, 13, 39, 13, 13, 13, 13, 13, 13, 13);
  assert.equal(savedPrefs.quality, "4K");
  assert.equal(nodes.setup.hidden, true);
  c.guideSetup();
  await keys(13, 39, 13, 37, 13, 13, 13, 13, 13, 13, 13);
  assert.equal(savedPrefs.quality, "auto");
  const pick = c.preferredIndex;
  const ts = ["por", "eng", "pt-BR"].map((language) => ({
    extra_info: JSON.stringify({ language }),
  }));
  assert.equal(c.trackName(ts[2]), messages.brazilianPortuguese);
  assert.equal(c.trackName(ts[0]), messages.portuguese);
  assert.equal(pick(ts, "AUDIO", "en"), 1);
  assert.equal(pick(ts, "AUDIO", "pt-BR"), 2);
  const sample = ["pt-BR", "por", "pt-PT", "spa", "jpn", "zho"].map(
    (language) => ({ extra_info: JSON.stringify({ language }) }),
  );
  for (const [i, code] of [
    "pt-BR",
    "pt",
    "pt-PT",
    "es",
    "ja",
    "zh-CN",
  ].entries()) {
    if (i === 1) continue;
    assert.equal(pick(sample, "AUDIO", code), i);
    c.DEVICE.subtitles = code;
    assert.equal(pick(sample, "TEXT", "en"), i);
  }
  c.DEVICE.subtitles = "pt-BR";
  assert.equal(pick(ts, "TEXT", "en"), 2);
  c.DEVICE.subtitles = "off";
  assert.equal(pick(ts, "TEXT", "en"), -1);
  c.DEVICE.subtitles = "pt-BR";
  assert.equal(pick(ts.slice(0, 1), "AUDIO", "en"), -1);
  assert.equal(pick(ts.slice(0, 1), "AUDIO", "pt-BR"), 0);
  assert.equal(nodes.cards.children.length, 7);
  await keys(38, 37, 13);
  assert.equal(nodes.prefTitle.textContent, messages.settings);
  await keys(13, 39, 10009, 40, 40, 13, 40, 13, 39, 13, 10009, 10009, 10009);
  assert.equal(savedPrefs.quality, "4K");
  assert.equal(savedPrefs.hidden.length, 1);
  assert.equal(savedPrefs.order[1], savedPrefs.hidden[0]);
  await keys(13, 40, 40, 40, 13, 13);
  assert.equal(nodes.prefList.children[0].className, "qr");
  await keys(10009, 40, 13);
  assert.equal(nodes.prefList.children.length, 5);
  await keys(10009, 10009, 40, 13, 40, 40, 13, 13);
  assert.equal(savedPrefs.quality, "4K");
  await keys(13, 40, 13, 10009, 10009);
  assert.equal(savedPrefs.quality, "auto");
  await keys(13, 40, 40, 13, 39, 10009, 10009);
  assert.notEqual(document.documentElement.lang, language);
  await keys(13, 40, 40, 13, 37, 10009, 10009);
  assert.equal(document.documentElement.lang, language);
  await keys(39, 40);
  await keys(...Array(10).fill(39));
  assert.equal(nodes.title.textContent, "item 10");
  await keys(13);
  assert.equal(nodes.app.hidden, true);
  assert.equal(nodes.preload.hidden, false);
  assert.equal(nodes.notice.hidden, true);
  assert.equal(nodes.now.textContent, "Film");
  listener.onbufferingprogress(65);
  assert.equal(nodes.preLine.style.width, "65%");
  listener.oncurrentplaytime(300);
  await tick();
  assert.equal(nodes.preload.hidden, true);
  assert.equal(nodes.playbar.hidden, true);
  assert.equal(c.trackName(c.tracks("TEXT")[0]), c.tr("czech"));
  await keys(40, ...Array(6).fill(39), 13);
  assert.equal(nodes.nerd.hidden, false);
  const details = nodes.measurements.children.flatMap((r) =>
    r.children.map((x) => x.textContent),
  );
  assert(details.includes("HDR10"));
  assert(details.includes(c.tr("notReported")));
  assert(details.some((t) => t.includes("1920 × 1080")));
  await keys(10009);
  assert.equal(nodes.nerd.hidden, true);
  const seeks = [];
  av.seekTo = (ms, done) => {
    seeks.push(ms);
    if (done) done();
  };
  const previousTimer = c.setTimeout;
  let loadFrame;
  c.setTimeout = (fn, ms) => {
    if (ms === 180) loadFrame = fn;
  };
  const frames = [];
  c.Image = class extends Elem {
    constructor() {
      super();
      frames.push(this);
    }
  };
  await keys(39);
  assert.equal(nodes.scrub.hidden, false);
  loadFrame();
  const first = frames.at(-1);
  await keys(39);
  loadFrame();
  first.onload();
  assert.equal(nodes.previewImage.children.length, 0);
  frames.at(-1).onload();
  assert.equal(nodes.previewImage.children.length, 1);
  await keys(10009);
  assert.equal(nodes.scrub.hidden, true);
  assert.deepEqual(seeks, []);
  await keys(39);
  loadFrame();
  frames.at(-1).onerror();
  assert.equal(nodes.previewImage.textContent, c.tr("previewMissing"));
  await keys(13);
  assert.equal(seeks.length, 1);
  c.setTimeout = previousTimer;
  c.Image = Elem;

  assert.equal(nodes.app.hidden, true);

  assert.deepEqual(
    calls.filter((a) => a.op === "play").map((a) => a.key),
    ["bad", "test"],
  );
  await keys(40, 39, 39, 39, 39, 39, 13, 39, 10009);
  assert.equal(savedPrefs.fontSize, 52);
  assert.equal(nodes.subtitle.style.fontSize, "52px");
  await keys(38);
  await keys(40, 39, 13);
  assert.equal(nodes.heading.textContent, messages.audio);
  await keys(10009, 39, 13);
  assert.equal(nodes.heading.textContent, messages.subtitles);
  await keys(13, 39, 13);
  assert.equal(nodes.heading.textContent, messages.changeSource);
  await keys(40, 13);
  assert.equal(calls.filter((a) => a.op === "play").at(-1).key, "hd");
  for (let i = 1; i <= 20; i++) listener.oncurrentplaytime(i * 1000);
  await keys(19, 415, 10009, 40, 13, 13, 13);
  assert.equal(nodes.app.hidden, true);
  assert.equal(calls.filter((c) => c.op === "sources").at(-1).episode, 1);
  assert.equal(
    nodes.now.textContent,
    messages.nowPlayingEpisode
      .replace("{title}", "Film")
      .replace("{season}", 1)
      .replace("{episode}", 1)
      .replace("{source}", "4K"),
  );
  for (let i = 1; i <= 20; i++) listener.oncurrentplaytime(i * 1000);
  listener.onstreamcompleted();
  await tick();
  await keys(13);
  assert.equal(calls.filter((c) => c.op === "sources").at(-1).episode, 2);
  listener.onstreamcompleted();
  await tick();
  await keys(10009, 10009, 10009, 38, 38, 37, 37, 13);
  assert.equal(nodes.search.hidden, false);
  nodes.query.value = "Dune";
  await keys(13);
  assert(calls.some((q) => q.text === "Dune"));
  assert.equal(
    nodes.row.textContent,
    messages.searchResults.replace("{query}", "Dune"),
  );
  let release;
  const saved = c.fetch;
  c.fetch = async (u, o) => {
    if (JSON.parse(o.body).op === "play")
      await new Promise((r) => (release = r));
    return saved(u, o);
  };
  await keys(13);
  assert(release);
  await keys(10009);
  release();
  await tick();
  assert.equal(nodes.player.hidden, true);
  assert.equal(nodes.app.hidden, false);
  console.log("Remote and playback tests passed", language);
})();
