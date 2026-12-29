"use strict";
let setupState;
function firstRun() {
  try {
    return !localStorage.getItem("fofu.setup");
  } catch {
    return false;
  }
}
function startSetup(config) {
  setupState = { ...config, step: 0, saving: false };
  mode = "setup";
  $("setup").hidden = false;
  renderSetup();
}
function renderSetup() {
  const { steps, step, values, choices, translate } = setupState;
  const field = steps[step];
  const list = choices[field];
  const value = values[field];
  const last = step === steps.length - 1;
  $("setupCount").textContent = step + 1 + " / " + steps.length;
  $("setupFill").style.width = ((step + 1) * 100) / steps.length + "%";
  $("setupTitle").textContent = translate(field);
  $("setupText").textContent = translate("guide_" + field);
  const option = $("setupOption");
  option.hidden = !list;
  if (list) {
    const label =
      typeof value === "boolean"
        ? translate(value ? "enabled" : "disabled")
        : {
            en: "English",
            "pt-BR": "Português (BR)",
            off: translate("subtitlesOff"),
            auto: translate("auto"),
          }[value] || (field === "setupConnect" ? translate(value) : value);
    option.textContent = label;
  }
  $("setupAction").textContent =
    "OK    " +
    translate(
      last
        ? "setupFinish"
        : field === "setupConnect" && value === "setupQR"
          ? "pair"
          : "setupNext",
    );
  $("setupBack").textContent = translate(step ? "setupBack" : "setupSkip");
}
async function setupKey(k) {
  const state = setupState;
  if (state.saving) return;
  const { values, choices, steps, step } = state;
  const field = steps[step],
    list = choices[field];
  const back = k === 27 || k === 10009;
  if (back && step > 0) state.step--;
  else if ((k === 37 || k === 39) && list) {
    const index = list.indexOf(values[field]);
    values[field] =
      list[(index + list.length + (k === 39 ? 1 : -1)) % list.length];
  } else if (
    k === 13 &&
    field === "setupConnect" &&
    values[field] === "setupQR"
  )
    return state.connect();
  else if (k === 13 && step < steps.length - 1) state.step++;
  else if (back || k === 13) {
    state.saving = true;
    try {
      if (!back) await state.save(values);
    } catch {
      state.saving = false;
      $("setupText").textContent = state.translate("setupError");
      return;
    }
    try {
      localStorage.setItem("fofu.setup", "1");
    } catch {}
    $("setup").hidden = true;
    setupState = null;
    state.exit(back);
    return;
  } else return;
  renderSetup();
}
