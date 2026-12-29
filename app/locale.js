function tr(key, values = {}) {
  return DEVICE.messages[key].replace(/\{(\w+)\}/g, (_, name) => values[name]);
}
