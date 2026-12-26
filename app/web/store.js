/* What a device remembers between visits. Private browsing may refuse storage,
   then everything still works until the page is closed. */
const memory = new Map();

export function load(key, fallback) {
  try {
    return JSON.parse(localStorage.getItem(`puzlaro.${key}`)) ?? fallback;
  } catch {
    return memory.get(key) ?? fallback;
  }
}

export function save(key, value) {
  memory.set(key, value);
  try {
    localStorage.setItem(`puzlaro.${key}`, JSON.stringify(value));
  } catch { /* keep it in memory only */ }
}

export function newId() {
  return [...crypto.getRandomValues(new Uint8Array(12))]
    .map(byte => byte.toString(16).padStart(2, '0')).join('');
}

export const device = load('device', null) ?? newId();
save('device', device);
