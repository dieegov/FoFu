"use strict";
const styleKeys = ["fontSize", "color", "background", "offset"];
const groups = [
  [
    "playback",
    "quality",
    "hdr",
    "maxSize",
    "autoplay",
    "skipIntro",
    "skipCredits",
  ],
  ["languages", "audio", "animation_audio", "subtitles", ...styleKeys],
  ["appearance", "language", "shelves", "hideWatched", "motion"],
  ["connection", "pair", "diagnostics", "version", "setupName"],
  ["advanced", "local", "clear", "reset"],
];
const helpKeys = {
  maxSize: "sizeHelp",
  skipIntro: "skipHelp",
  skipCredits: "skipHelp",
  offset: "timingHelp",
  hideWatched: "watchHelp",
  version: "updateHelp",
  pair: "pairHelp",
};
let prefs = {},
  draft,
  group = 0,
  row = 0,
  page = "",
  quick = false,
  busy = false,
  revision = 0,
  poll,
  refresh = false;
function installPreferences(home) {
  features = home;
  prefs = home.prefs || {};
  if (home.messages) DEVICE.messages = home.messages;
  if (prefs.language) DEVICE.language = prefs.language;
  if (prefs.subtitles) DEVICE.subtitles = prefs.subtitles;
  document.documentElement.lang = DEVICE.language;
  names.splice(
    0,
    names.length,
    ...["home", "movies", "shows", "myNas", "watchlist", "search"].map((key) =>
      tr(key),
    ),
    "⚙",
  );
  $("searchTitle").textContent = tr("search");
  $("query").placeholder = tr("searchPlaceholder");
  $("searchInfo").textContent = tr("searchInstructions");
  $("profile").textContent = home.profile;
  recent = home.recent;
  subtitleStyle($("subtitle"), prefs);
}
function subtitleStyle(node, values) {
  node.style.fontSize = (values.fontSize || 44) + "px";
  node.style.color =
    { yellow: "#ffe37c", mint: "#72f6cb" }[values.color] || "white";
  node.style.background =
    { black: "#000", dim: "rgba(0,0,0,.68)" }[values.background] ||
    "transparent";
}
function arranged(list, values, editing = false) {
  const order = values.order || [];
  const id = (r) => r.type + "." + r.row;
  function rank(r) {
    const i = order.indexOf(id(r));
    return i < 0 ? order.length : i;
  }
  const sorted = list
    .map((r) => ({ ...r, id: id(r) }))
    .sort((a, b) => rank(a) - rank(b));
  if (editing) return sorted;
  const visible = sorted.filter((r) => !(values.hidden || []).includes(r.id));
  return visible.length ? visible : sorted.slice(0, 1);
}
function openSettings(shortcut = false) {
  if (!features.options) {
    toast(tr("reconnecting"));
    return;
  }
  quick = shortcut;
  if (quick) {
    hideBar();
    $("subtitle").hidden = true;
  }
  mode = "settings";
  group = features.configured === false ? 3 : 0;
  row = 0;
  page = quick || features.configured === false ? "fields" : "groups";
  draft = JSON.parse(JSON.stringify(prefs));
  refresh = false;
  $("preferences").hidden = false;
  drawSettings();
}
function fieldKeys() {
  return quick ? styleKeys : groups[group].slice(1);
}
function valueText(key) {
  const v = draft[key];
  if (typeof v === "boolean") return tr(v ? "enabled" : "disabled");
  if (key === "maxSize") return v ? v + " GB" : tr("unlimited");
  if (key === "offset") return (v > 0 ? "+" : "") + v + " ms";
  if (key === "fontSize") return v + " px";
  if (key === "version") return features.version;
  if (v === undefined) return "›";
  return (
    { ...languageNames, off: tr("subtitlesOff") }[v] ||
    DEVICE.messages[v] ||
    String(v)
  );
}
function line(parent, label, value, focus, active = false) {
  const node = el(
    "div",
    "prefLine" + (focus ? " chosen" : active ? " currentGroup" : ""),
  );
  node.appendChild(el("span", "", label));
  if (value) node.appendChild(el("b", "", value));
  parent.appendChild(node);
}
function drawSettings() {
  const box = $("preferences"),
    side = $("prefSide"),
    list = $("prefList"),
    sample = $("sample");
  box.className = (quick ? "quick " : "") + (draft.motion ? "smooth" : "");
  side.textContent = "";
  list.textContent = "";
  sample.hidden = true;
  $("prefTitle").textContent = quick ? tr("subtitleStyle") : tr("settings");
  $("prefProfile").textContent = features.profile;
  groups.forEach(([name], i) =>
    line(side, tr(name), "", page === "groups" && i === group, i === group),
  );
  const keys = fieldKeys(),
    key = keys[row];
  $("prefSection").textContent = quick ? "" : tr(groups[group][0]);
  $("prefHelp").textContent =
    features.configured === false ? tr("pairPrompt") : "";
  $("prefGuide").textContent = tr(
    page === "groups"
      ? "settingsNav"
      : quick
        ? "styleHint"
        : features.options[key]
          ? "settingsEdit"
          : "settingsAction",
  );
  if (page === "shelves") {
    const shelves = arranged(rails(0, null, true), draft, true);
    $("prefSection").textContent = tr("shelves");
    const start = Math.max(0, Math.min(row - 3, shelves.length - 7));
    shelves
      .slice(start, start + 7)
      .forEach((item, i) =>
        line(
          list,
          item.name,
          tr(draft.hidden.includes(item.id) ? "hide" : "showRow"),
          start + i === row,
        ),
      );
    $("prefGuide").textContent = tr("shelvesHint");
    return;
  }
  if (page === "confirm") {
    $("prefSection").textContent = tr("reset");
    $("prefHelp").textContent = tr("resetHelp");
    line(list, tr("cancel"), "", !row);
    line(list, tr("confirm"), "", !!row);
    return;
  }
  if (page === "error") {
    $("prefHelp").textContent = tr("saveFailed");
    $("prefGuide").textContent = "";
    return;
  }
  keys.forEach((name, i) => {
    const focus = page === "fields" && row === i;
    const value = valueText(name);
    line(
      list,
      tr(name === "audio" ? "movieAudio" : name),
      focus && features.options[name] ? "‹  " + value + "  ›" : value,
      focus,
    );
  });
  if (helpKeys[key] && features.configured !== false)
    $("prefHelp").textContent = tr(helpKeys[key]);
  if (styleKeys.includes(key) || quick) {
    sample.hidden = false;
    sample.textContent = tr("sample");
    subtitleStyle(sample, draft);
    if (quick && key === "offset") syncSubtitle(draft.offset);
  }
}
function syncSubtitle(offset) {
  try {
    av.setSubtitlePosition(offset);
  } catch {
    if (offset) toast(tr("actionUnavailable"));
  }
}
function endPage() {
  revision++;
  clearInterval(poll);
  if (page === "pair") api("cancelPair").catch(() => {});
  page = "fields";
  if (setupState) {
    $("preferences").hidden = true;
    mode = "setup";
    setupState.values.setupConnect = "setupKeep";
    $("setup").hidden = false;
    renderSetup();
    return;
  }
  drawSettings();
}
async function action(key) {
  if (key === "setupName") return guideSetup(true);
  if (key === "shelves" || key === "reset") {
    page = key === "reset" ? "confirm" : "shelves";
    row = 0;
    drawSettings();
    return;
  }
  const id = ++revision;
  page = key;
  const list = $("prefList");
  list.textContent = tr("loading");
  $("prefGuide").textContent = tr("back");
  $("prefSection").textContent = tr(key);
  try {
    if (key === "pair") {
      const response = await api("pair", {
        language: setupState?.values.language || draft.language,
      });
      if (id !== revision) {
        if (page !== "pair") api("cancelPair").catch(() => {});
        return;
      }
      list.textContent = "";
      const qr = el("img", "qr");
      qr.src = response.qr;
      list.appendChild(qr);
      $("prefHelp").textContent = tr("pairHelp");
      poll = setInterval(async () => {
        try {
          if (
            id !== revision ||
            (await api("pairStatus")).active ||
            id !== revision
          )
            return;
          clearInterval(poll);
          const home = await api("home");
          if (id !== revision) return;
          features = home;
          refresh = true;
          row = 1;
          endPage();
          toast(tr("pairDone"));
        } catch {
          if (id === revision) {
            endPage();
            toast(tr("failed"));
          }
        }
      }, 2000);
      return;
    }
    if (key === "diagnostics") {
      const start = Date.now();
      await api("event", { event: "ping", ms: 0 });
      const delay = Date.now() - start;
      const checks = await api("diagnostics");
      if (id !== revision) return;
      list.textContent = "";
      line(list, tr("bridge"), delay + " ms");
      line(list, tr("devicePlayer"), tr(av ? "connected" : "failed"));
      for (const name of ["catalog", "jellyfin", "torbox"])
        line(
          list,
          { jellyfin: "Jellyfin", torbox: "TorBox" }[name] || tr("catalog"),
          tr(checks[name]),
        );
      return;
    }
    if (key === "version") {
      list.textContent = tr("currentVersion", {
        app: DEVICE.version,
        server: features.version,
      });
      return;
    }
    if (key === "clear") {
      await api("clear");
      cache.clear();
      refresh = true;
      if (id === revision) {
        endPage();
        toast(tr("cleared"));
      }
    }
  } catch {
    if (id === revision) {
      endPage();
      toast(tr("failed"));
    }
  }
}
async function finishSettings(discard = false) {
  const changed = !discard && JSON.stringify(draft) !== JSON.stringify(prefs);
  if (changed) {
    busy = true;
    $("prefGuide").textContent = tr("loading");
    try {
      const response = await api("save", {
        profileId: features.profileId,
        values: draft,
      });
      installPreferences({ ...features, ...response });
      refresh = true;
      toast(tr("saved"), 1600);
    } catch {
      page = "error";
      drawSettings();
      return;
    } finally {
      busy = false;
    }
  }
  $("preferences").hidden = true;
  $("sample").hidden = true;
  if (quick) {
    mode = "player";
    $("subtitle").hidden = false;
    syncSubtitle(prefs.offset);
    bar();
    return;
  }
  if (refresh) {
    cache.clear();
    const query = rows[y]?.text;
    rows = rails(tab, query);
    y = Math.min(y, rows.length - 1);
    loadRail();
  }
  mode = "nav";
  nav = 6;
  drawNav();
  highlight();
}
function settingsKey(k) {
  if (busy) return;
  if (quick && k === 413) {
    stop();
    return;
  }
  if (quick && [415, 19, 10252].includes(k)) {
    playerKey(k);
    hideBar();
    return;
  }
  const backKey = k === 10009 || k === 27,
    ok = k === 13,
    vertical = k === 38 ? -1 : k === 40 ? 1 : 0,
    dir = k === 37 ? -1 : k === 39 ? 1 : 0;
  if (page === "error") {
    if (ok || backKey) finishSettings(backKey);
    return;
  }
  if (page === "groups") {
    if (backKey) return finishSettings();
    if (vertical) {
      group = (group + groups.length + vertical) % groups.length;
      row = 0;
    }
    if (ok || dir > 0) page = "fields";
  } else if (page === "fields") {
    if (backKey) {
      if (quick) return finishSettings();
      page = "groups";
      row = 0;
    } else {
      const keys = fieldKeys(),
        key = keys[row],
        values = features.options[key];
      if (vertical) row = (row + keys.length + vertical) % keys.length;
      else if (values && (dir || ok))
        draft[key] =
          values[
            (values.indexOf(draft[key]) + values.length + (dir || 1)) %
              values.length
          ];
      else if (!values && (ok || dir > 0)) return action(key);
    }
  } else if (page === "confirm") {
    if (vertical) row = 1 - row;
    if (ok || backKey) {
      if (ok && row) draft = JSON.parse(JSON.stringify(features.defaults));
      page = "fields";
      row = fieldKeys().indexOf("reset");
    }
  } else if (page === "shelves") {
    const shelves = arranged(rails(0, null, true), draft, true),
      entry = shelves[row];
    if (backKey) {
      page = "fields";
      row = fieldKeys().indexOf("shelves");
    } else if (vertical)
      row = Math.max(0, Math.min(shelves.length - 1, row + vertical));
    else if (dir && shelves[row + dir]) {
      shelves.splice(row, 1);
      row += dir;
      shelves.splice(row, 0, entry);
      draft.order = shelves.map((r) => r.id);
    } else if (ok) {
      if (draft.hidden.includes(entry.id))
        draft.hidden = draft.hidden.filter((v) => v !== entry.id);
      else if (shelves.filter((r) => !draft.hidden.includes(r.id)).length > 1)
        draft.hidden.push(entry.id);
      else toast(tr("lastRow"));
    }
  } else {
    if (backKey || ok) endPage();
    return;
  }
  drawSettings();
}

function guideSetup(replay = false) {
  if (!replay) draft = JSON.parse(JSON.stringify(prefs));
  const values = {
    ...draft,
    setupConnect:
      features.configured && (features.jf || features.meteor)
        ? "setupKeep"
        : "setupQR",
  };
  $("preferences").hidden = true;
  startSetup({
    values,
    steps: [
      "language",
      "setupConnect",
      "quality",
      "hdr",
      "audio",
      "animation_audio",
      "subtitles",
      "autoplay",
      "setupEnd",
    ],
    choices: { ...features.options, setupConnect: ["setupQR", "setupKeep"] },
    translate: (key) =>
      DEVICE.guideLanguages?.[values.language]?.[key] || tr(key),
    connect() {
      $("setup").hidden = true;
      mode = "settings";
      quick = false;
      group = 3;
      row = 0;
      $("preferences").hidden = false;
      drawSettings();
      action("pair");
    },
    async save() {
      const { setupConnect, ...updated } = values;
      if (JSON.stringify(updated) !== JSON.stringify(prefs)) {
        const response = await api("save", {
          profileId: features.profileId,
          values: updated,
        });
        installPreferences({ ...features, ...response });
      } else installPreferences(features);
    },
    exit(skipped) {
      if (skipped && replay) {
        mode = "settings";
        page = "fields";
        group = 3;
        row = 3;
        $("preferences").hidden = false;
        drawSettings();
        return;
      }
      cache.clear();
      openTab(0);
      if (features.configured === false) openSettings();
    },
  });
}
