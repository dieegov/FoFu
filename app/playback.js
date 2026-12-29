"use strict";
let infoData = {},
  statsOpen = false,
  statsTimer,
  frameStarted = false,
  startedAt = 0,
  firstFrame = 0,
  bufferCount = 0;
let lastSecond = -1,
  lastDuration = -1,
  durationLabel = "";
function refreshTime() {
  const position = target ?? pos;
  const second = Math.floor(position / 1000);
  if (second === lastSecond && duration === lastDuration) return;
  if (duration !== lastDuration) {
    durationLabel = fmt(duration);
    lastDuration = duration;
  }
  lastSecond = second;
  $("times").textContent = fmt(position) + "  /  " + durationLabel;
  $("fill").style.width =
    (duration ? Math.min(100, (100 * position) / duration) : 0) + "%";
}
function preload(item, stage) {
  toast("");
  const splash = $("preload");
  if (!startedAt) startedAt = Date.now();
  const art = imageURL(item.hero || item.poster, !!item.hero);
  $("preArt").style.backgroundImage = art ? 'url("' + art + '")' : "none";
  $("preTitle").textContent = item.title;
  $("preStage").textContent = tr(stage);
  $("preLine").className = "pending";
  $("preLine").style.width = "30%";
  splash.className =
    typeof prefs !== "undefined" && prefs.motion === false ? "still" : "";
  splash.hidden = false;
}
function buffering(id, percent) {
  if (id !== run) return;
  if (frameStarted) {
    if (percent === 0 && $("waiting").hidden) bufferCount++;
    $("waiting").hidden = percent >= 100;
    return;
  }
  $("preStage").textContent = tr("buffering");
  if (Number.isFinite(percent) && percent > 0) {
    $("preLine").className = "";
    $("preLine").style.width = Math.min(100, percent) + "%";
  }
}
function dismissPreload() {
  startedAt = 0;
  $("preload").hidden = true;
  $("waiting").hidden = true;
}
function firstPicture(id) {
  if (id !== run || frameStarted) return;
  frameStarted = true;
  firstFrame = Math.max(0, Date.now() - startedAt);
  dismissPreload();
  readInfo(id, 0);
}
async function readInfo(id, attempt) {
  if (run !== id || !ticket) return;
  try {
    const data = await api("mediaInfo", { key: ticket });
    if (run !== id) return;
    infoData = data || {};
    if (infoData.info) {
      if (statsOpen) drawStats();
      return;
    }
  } catch {}
  if (attempt < 3 && run === id)
    setTimeout(() => readInfo(id, attempt + 1), [750, 1500, 3000][attempt]);
}
function extra(track) {
  try {
    const value = track?.extra_info;
    return (typeof value === "string" ? JSON.parse(value) : value) || {};
  } catch {
    return {};
  }
}
function trackLanguage(t) {
  const meta = extra(t);
  return (
    [
      meta.language,
      meta.track_lang,
      meta.track_language,
      meta.lang,
      t?.language,
    ].find(
      (v) =>
        typeof v === "string" &&
        v.trim() &&
        !/^(und|unknown|zxx)$/i.test(v.trim()),
    ) || ""
  );
}
function mediaTracks(kind) {
  const list = av.getTotalTrackInfo().filter((t) => t.type === kind);
  const file = infoData.info?.[kind === "TEXT" ? "text" : "audio"];
  if (!file || file.length !== list.length) return list;
  const baseLanguage = (s) =>
    String(s).toLowerCase().split(/[-_]/)[0].slice(0, 2);
  if (
    list.some(
      (t, i) =>
        trackLanguage(t) &&
        file[i].lang &&
        baseLanguage(trackLanguage(t)) !== baseLanguage(file[i].lang),
    )
  )
    return list;
  return list.map((t, i) =>
    trackLanguage(t)
      ? t
      : {
          type: t.type,
          index: t.index,
          extra_info: t.extra_info,
          language: file[i].lang,
        },
  );
}
function codec(value) {
  const code = String(value || "").toUpperCase();
  return (
    {
      EAC3: "Dolby Digital Plus",
      "EC-3": "Dolby Digital Plus",
      AC3: "Dolby Digital",
      "AC-3": "Dolby Digital",
      TRUEHD: "Dolby TrueHD",
      H265: "HEVC",
      H264: "H.264",
    }[code] || code
  );
}
function drawStats() {
  const media = infoData.info || {};
  let streams = [];
  try {
    streams = av.getCurrentStreamInfo() || [];
  } catch {}
  const video = extra(streams.find((t) => t.type === "VIDEO"));
  const active = streams.find((t) => t.type === "AUDIO");
  const audio = extra(active);
  let selectedAudio = audioIdx;
  try {
    if (active)
      selectedAudio = tracks("AUDIO").findIndex(
        (t) => t.index === active.index,
      );
  } catch {}
  const fileAudio = media.audio || [];
  let track = fileAudio.length === 1 ? fileAudio[0] : null;
  try {
    if (fileAudio.length === tracks("AUDIO").length && selectedAudio >= 0)
      track = fileAudio[selectedAudio];
  } catch {}
  const size = infoData.size;
  const resolution = (w, h) =>
    Number(w) > 0 && Number(h) > 0 ? w + " × " + h : "";
  const join = (...parts) => parts.filter(Boolean).join("  ·  ");
  const rate = media.fps ? media.fps + " fps" : "";
  const format = join(codec(media.codec), media.pixel, media.color);
  const source = choices[current];
  const box = $("measurements");
  box.textContent = "";
  function row(label, value) {
    const item = el("div", "metric");
    item.appendChild(el("span", "", tr(label)));
    item.appendChild(el("b", "", value || "—"));
    box.appendChild(item);
  }
  box.appendChild(el("h3", "", tr("fileInfo")));
  row("provider", infoData.provider || source?.name);
  row("video", join(resolution(media.width, media.height), rate));
  row("encoding", format);
  row("dynamicRange", media.range);
  row(
    "audio",
    join(
      codec(track?.codec),
      track?.profile,
      track?.channels ? track.channels + " ch" : "",
    ),
  );
  row(
    "fileSize",
    size
      ? join(
          (size / 1073741824).toFixed(2) + " GiB",
          duration
            ? tr("meanRate", {
                rate: ((size * 8) / duration / 1000).toFixed(1),
              })
            : "",
        )
      : "",
  );
  box.appendChild(el("h3", "", "Samsung AVPlay"));
  row(
    "video",
    join(
      resolution(video.Width || video.width, video.Height || video.height),
      codec(video.fourCC),
    ),
  );
  row(
    "audio",
    join(
      codec(audio.fourCC),
      audio.channels ? audio.channels + " ch" : "",
      audio.sample_rate ? audio.sample_rate + " Hz" : "",
    ),
  );
  let sub = tr("subtitlesOff");
  try {
    if (textIdx >= 0) sub = trackName(tracks("TEXT")[textIdx]);
  } catch {
    sub = "—";
  }
  row("subtitles", sub);
  row("outputMode", tr("notReported"));
  row("startupTime", firstFrame ? firstFrame + " ms" : "");
  row("stalls", String(bufferCount));
  row("position", fmt(pos) + " / " + fmt(duration));
}
function closeStats() {
  clearInterval(statsTimer);
  statsOpen = false;
  $("nerd").hidden = true;
}
function openStats() {
  hideBar();
  statsOpen = true;
  $("nerd").hidden = false;
  $("statsTitle").textContent = tr("stats");
  $("statsExit").textContent = tr("closeInfo");
  drawStats();
  statsTimer = setInterval(drawStats, 1500);
}
function resetPresentation() {
  clearPreview();
  closeStats();
  $("waiting").hidden = true;
  frameStarted = false;
  firstFrame = 0;
  infoData = {};
  bufferCount = 0;
  lastSecond = -1;
}

let previewTimer,
  previewVersion = 0,
  resumePreview = false;
function clearPreview() {
  clearTimeout(previewTimer);
  previewVersion++;
  target = null;
  $("scrub").hidden = true;
  $("previewImage").textContent = "";
  $("subtitle").style.visibility = "";
}
function beginScrub(dir, repeat = false) {
  if (target === null) {
    resumePreview = !paused;
    if (!paused) av.pause();
    paused = true;
    closeStats();
    hideBar();
    $("subtitle").style.visibility = "hidden";
    $("scrub").hidden = false;
    $("previewHint").textContent = tr("previewHint");
  }
  const step = repeat ? 30000 : 10000;
  const next = Math.max(
    0,
    Math.min(duration - 500, (target ?? pos) + dir * step),
  );
  if (next === target) return;
  target = next;
  const version = ++previewVersion;
  $("previewTime").textContent = fmt(target) + "  /  " + fmt(duration);
  $("previewProgress").style.width = (100 * target) / duration + "%";
  const box = $("previewImage");
  box.classList.toggle("skeleton", true);
  box.textContent = tr("previewLoading");
  clearTimeout(previewTimer);
  previewTimer = setTimeout(() => {
    if (version !== previewVersion) return;
    const image = new Image();
    image.onload = () => {
      if (version !== previewVersion) return;
      box.textContent = "";
      box.classList.toggle("skeleton", false);
      box.appendChild(image);
    };
    image.onerror = () => {
      if (version === previewVersion) {
        box.classList.toggle("skeleton", false);
        box.textContent = tr("previewMissing");
      }
    };
    image.src =
      base + "/thumb/" + ticket + "/" + Math.floor(target / 1000) + ".jpg";
  }, 180);
}
function scrubKey(k, repeat) {
  if (k === 413) return stop();
  if (k === 37 || k === 39) return beginScrub(k === 39 ? 1 : -1, repeat);
  const confirm = [13, 415, 10252].includes(k);
  if (!confirm && ![27, 10009].includes(k)) return;
  const dest = target;
  const resume = confirm || resumePreview;
  const id = run;
  clearPreview();
  const version = previewVersion;
  function finish(failed) {
    if (id !== run || version !== previewVersion) return;
    if (confirm && !failed) pos = dest;
    if (failed) toast(tr("seekFailed"));
    if (resume && !document.hidden) {
      try {
        av.play();
        paused = false;
      } catch {
        toast(tr("seekFailed"));
      }
    }
    bar();
  }
  if (!confirm) return finish(false);
  try {
    av.seekTo(
      dest,
      () => finish(false),
      () => finish(true),
    );
  } catch {
    finish(true);
  }
}
