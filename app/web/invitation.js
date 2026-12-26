/* QR code for guests. On the computer with the container it may ask for the address once. */
import { t } from '/i18n.js';

function element(tag, properties = {}, ...children) {
  const result = Object.assign(document.createElement(tag), properties);
  result.append(...children);
  return result;
}

/* `url` is null when the brain does not know its address yet, `code` is the picture. */
export async function loadInvitation() {
  const { url, editable } = await (await fetch('/invitation')).json();
  return { url, editable, code: url && codeFor(url) };
}

const codeFor = url => `/invitation.svg?url=${encodeURIComponent(url)}`;

export class Invitation {
  constructor(container) {
    this.container = container;
    this.visible = false;
  }

  show(visible) {
    if (visible && !this.visible) this.#load();
    this.visible = visible;
  }

  async #load() {
    try {
      this.#render(await loadInvitation());
    } catch {
      this.visible = false; // try again on the next change
    }
  }

  #render({ url, editable }) {
    if (!url) { this.#ask(); return; }
    const box = element('div', { className: 'invitation' },
      element('img', { src: codeFor(url), alt: t('guest.qr') }),
      element('p', {}, t('guest.scan'), element('br'), url));
    this.container.replaceChildren(box);
    if (editable) {
      const change = element('button', { className: 'plain', textContent: t('guest.change') });
      change.addEventListener('click', () => this.#ask());
      this.container.append(change);
    }
  }

  #ask() {
    const input = element('input', { name: 'address', inputMode: 'decimal', autocomplete: 'off', required: true });
    const problem = element('p', { role: 'alert' });
    const form = element('form', { className: 'address' },
      element('label', {}, t('guest.address'), input),
      element('p', { className: 'hint', textContent: t('guest.where') }),
      element('button', { className: 'control', textContent: t('guest.save') }),
      problem);
    form.addEventListener('submit', async event => {
      event.preventDefault();
      const response = await fetch('/invitation', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ address: input.value.trim() }),
      }).catch(() => null);
      if (response?.ok) this.#render(await response.json());
      else problem.textContent = t('guest.wrong');
    });
    this.container.replaceChildren(form);
  }
}
