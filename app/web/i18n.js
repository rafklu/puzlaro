const texts = await (await fetch('/i18n/pl.json')).json();
const plural = new Intl.PluralRules('pl');

export function t(key, values = {}) {
  return (texts[key] ?? key).replace(/\{(\w+)\}/g, (match, name) => values[name] ?? match);
}

/* 1 element, 2 elementy, 5 elementów */
export function pieces(n) {
  const form = plural.select(n);
  return t(`count.${form === 'one' || form === 'few' ? form : 'many'}`, { n });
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
