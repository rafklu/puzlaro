import { written } from '/markers.js';

/* Photos waiting to be sent. They are kept in IndexedDB, so a reload does not lose them. */
const DELAYS = [1000, 2000, 5000, 10000];
const TIMEOUT = 60000;
const MOST = 60; // about 250 MB; above this only photos after clicks are kept

function openStore() {
  return new Promise(resolve => {
    try {
      const request = indexedDB.open('puzlaro', 1);
      request.onupgradeneeded = () => request.result.createObjectStore('photos', { keyPath: 'id' });
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => resolve(null); // private browsing: keep them in memory only
    } catch { resolve(null); }
  });
}

export class Outbox {
  #waiting = new Map(); // id -> { id, device, game, number, reason, at, width, height, blob }, without a
                       // number when it shows what we made after a game
  #store = openStore();
  #sending = false;
  #failures = 0;
  #timer = 0;

  /* `onChange()` is called whenever the number of waiting photos changes. */
  constructor(onChange) {
    this.onChange = onChange;
    addEventListener('online', () => this.send());
    this.#restore();
  }

  get size() { return this.#waiting.size; }

  add(photo) {
    if (this.size >= MOST && photo.reason === 'idle') return;
    this.#waiting.set(photo.id, photo);
    this.#change(store => store.put(photo));
    this.onChange();
    this.send();
  }

  /* One photo at a time, the oldest first. */
  async send() {
    if (this.#sending) return;
    this.#sending = true;
    clearTimeout(this.#timer);
    while (this.size) {
      const [photo] = this.#waiting.values();
      if (!await this.#upload(photo)) {
        this.#timer = setTimeout(() => this.send(), DELAYS[Math.min(this.#failures++, DELAYS.length - 1)]);
        break;
      }
      this.#failures = 0;
      this.#waiting.delete(photo.id);
      this.#change(store => store.delete(photo.id));
      this.onChange();
    }
    this.#sending = false;
  }

  /* True when the photo no longer has to wait: it arrived, or the brain will never take it. */
  async #upload({ id, device, game, number, reason, at, width, height, blob, markers }) {
    try {
      const query = new URLSearchParams({ id, device, at, width, height });
      if (markers) query.set('markers', written(markers)); // also when there are none in the photo
      const path = reason === 'result' ? `/games/${game}/result` : `/photos/${game}/${number}`;
      const response = await fetch(`${path}?${query}`, {
        method: 'POST', body: blob, signal: AbortSignal.timeout(TIMEOUT),
      });
      return response.ok || [404, 413, 415, 422, 507].includes(response.status);
    } catch {
      return false;
    }
  }

  async #restore() {
    const store = await this.#store;
    if (!store) return;
    const request = store.transaction('photos').objectStore('photos').getAll();
    request.onsuccess = () => {
      const newer = [...this.#waiting];
      this.#waiting = new Map([...request.result.sort((a, b) => a.at - b.at).map(p => [p.id, p]), ...newer]);
      this.onChange();
      this.send();
    };
  }

  async #change(action) {
    const store = await this.#store;
    try {
      if (store) action(store.transaction('photos', 'readwrite').objectStore('photos'));
    } catch { /* no room on the phone: the photo still waits in memory */ }
  }
}
