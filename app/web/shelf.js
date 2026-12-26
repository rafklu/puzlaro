/* The shelf as this device knows it, and everything it can ask the brain to do with it. */
import { device, newId } from '/store.js';

const LONGER_SIDE = 1600; // enough for a whole laptop screen, about 0.4 MB
const QUALITY = 0.85;
const TIMEOUT = 30000;

async function send(method, path, body) {
  const response = await fetch(path, {
    method, body: body instanceof Blob ? body : JSON.stringify(body), signal: AbortSignal.timeout(TIMEOUT),
  });
  if (!response.ok) throw new Error(`${path}: ${response.status}`);
}

/* The camera gives several megabytes, too much for a page with the whole collection. */
export async function smaller(blob) {
  const picture = await createImageBitmap(blob);
  const scale = Math.min(1, LONGER_SIDE / Math.max(picture.width, picture.height));
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(picture.width * scale);
  canvas.height = Math.round(picture.height * scale);
  canvas.getContext('2d').drawImage(picture, 0, 0, canvas.width, canvas.height);
  picture.close();
  return new Promise((resolve, reject) => {
    canvas.toBlob(made => (made ? resolve(made) : reject(new Error('no picture'))), 'image/jpeg', QUALITY);
  });
}

export const boxOf = puzzle => (puzzle.box ? `/puzzles/${puzzle.id}/box.jpg?v=${puzzle.box}` : null);

/* The photo of what we made in a game, newest version. */
export const resultOf = game => (game?.result ? `/games/${game.game}/result.jpg?v=${game.result}` : null);

export const saveDetails = (id, details) => send('PUT', `/puzzles/${id}`, details);
export const saveBox = async (id, blob) => send('POST', `/puzzles/${id}/box`, await smaller(blob));
export const remove = id => send('DELETE', `/puzzles/${id}`);

export async function loadPuzzles() {
  const response = await fetch('/shelf', { signal: AbortSignal.timeout(TIMEOUT) });
  if (!response.ok) throw new Error(response.status);
  return (await response.json()).puzzles;
}

export class Shelf extends EventTarget {
  puzzles = null; // null until the first answer
  failed = false; // the brain did not answer the last time
  busy = false; // a change is on its way
  draft = null; // { id, blob, url, name, size, ean }: a new puzzle, not on the shelf yet

  find(id) { return this.puzzles?.find(puzzle => puzzle.id === id); }

  load() { return this.#ask(async () => { this.puzzles = await loadPuzzles(); }); }

  /* Starts a draft. `blob` is null without a photo, `known` is what the barcode said. */
  begin(blob, { name = '', size = null, ean = null } = {}) {
    this.forget();
    this.draft = { id: newId(), blob, url: blob && URL.createObjectURL(blob), name, size, ean };
  }

  forget() {
    if (this.draft?.url) URL.revokeObjectURL(this.draft.url);
    this.draft = null;
  }

  /* Puts the draft on the shelf. It stays when that fails, so nothing has to be done again. */
  add(size) {
    const { id, blob, name, ean } = this.draft;
    return this.#change(async () => {
      await saveDetails(id, { size, name, ean });
      if (blob) await saveBox(id, blob);
      this.puzzles = await loadPuzzles();
    });
  }

  /* The puzzle for the game that will start next. */
  choose(id) { return this.#change(() => send('PUT', '/next-puzzle', { puzzle: id })); }

  /* Counts from zero: the attempt in progress, otherwise the whole history. */
  reset(id) {
    return this.#change(async () => {
      await send('POST', `/puzzles/${id}/reset`, {});
      this.puzzles = await loadPuzzles();
    });
  }

  assign(game, id) {
    return this.#change(() => send('PUT', `/games/${game}/puzzle`, { puzzle: id, id: newId(), device }));
  }

  /* Returns true when it worked. One change at a time, so a double tap does nothing. */
  async #change(action) {
    if (this.busy) return false;
    this.busy = true;
    const worked = await this.#ask(action);
    this.busy = false;
    return worked;
  }

  async #ask(action) {
    try {
      await action();
      this.failed = false;
    } catch {
      this.failed = true;
    }
    this.dispatchEvent(new Event('change'));
    return !this.failed;
  }
}
