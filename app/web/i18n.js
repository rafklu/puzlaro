const texts = await (await fetch('/i18n/pl.json')).json();
const plural = new Intl.PluralRules('pl');

export function t(key, values = {}) {
  return (texts[key] ?? key).replace(/\{(\w+)\}/g, (match, name) => values[name] ?? match);
}

function counted(what, n) {
  const form = plural.select(n);
  return t(`${what}.${form === 'one' || form === 'few' ? form : 'many'}`, { n });
}

/* 1 element, 2 elementy, 5 elementów */
export const pieces = n => counted('count', n);
export const photos = n => counted('photo', n);
export const cameras = n => counted('cameras', n);

export const missing = n => counted('missing', n);
export const solved = n => counted('solved', n);

const DAY = new Intl.DateTimeFormat('pl', { day: 'numeric', month: 'short', year: 'numeric' });

/* 26 gru 2026 */
export const day = at => DAY.format(at);

/* 0,4 s, 11,9 s, 2:10 */
export function pace(ms) {
  if (ms >= 59_950) return duration(ms);
  return `${(ms / 1000).toLocaleString('pl', { minimumFractionDigits: 1, maximumFractionDigits: 1 })} s`;
}

export function duration(ms) {
  const seconds = Math.floor(ms / 1000);
  const pad = value => String(value).padStart(2, '0');
  const [h, m, s] = [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60];
  return h ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`;
}

export function translatePage() {
  for (const element of document.querySelectorAll('[data-i18n]')) {
    element.textContent = t(element.dataset.i18n);
  }
}
