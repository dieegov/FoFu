const languageNames = {
  en: "English",
  "pt-BR": "Português (BR)",
  "pt-PT": "Português (PT)",
  es: "Español",
  ja: "日本語",
  "zh-CN": "简体中文",
};
function tr(key, values = {}) {
  const active =
    typeof setupState !== "undefined" && setupState?.values.language;
  const text = DEVICE.guideLanguages?.[active]?.[key] ?? DEVICE.messages[key];
  return text.replace(/\{(\w+)\}/g, (_, name) => values[name]);
}
