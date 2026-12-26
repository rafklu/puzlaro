const texts = await (await fetch('/i18n/pl.json')).json();

export const t = key => texts[key] ?? key;

export function translatePage() {
  for (const element of document.querySelectorAll('[data-i18n]')) {
    element.textContent = t(element.dataset.i18n);
  }
}
