/* The remote screen: three jigsaw pieces. Look and motion as in docs/remote-model.html. */
import { duration, pieces, t } from '/i18n.js';
import { blend, outlines, shapesOf } from '/shape.js';

const $ = id => document.getElementById(id);
const calm = matchMedia('(prefers-reduced-motion: reduce)');
const DURATION = 300;

export function setText(element, text) {
  if (element.textContent !== text) element.textContent = text;
}

export class Remote {
  #game = null;
  #shapes = null;
  #count = -1;
  #drawn = null;
  #frame = 0;

  constructor({ onPiece, onUndo, onPause }) {
    for (const [id, action] of [['big', onPiece], ['undo', onUndo], ['pause', onPause]]) {
      $(id).addEventListener('click', action);
      $(id).addEventListener('keydown', event => {
        if (event.key === 'Enter' && !event.repeat) { event.preventDefault(); action(); }
      });
    }
    $('big').setAttribute('aria-label', t('remote.piece'));
    setText($('undo').lastChild, t('remote.undo'));
  }

  show(view, connected) {
    if (view.game !== this.#game) {
      this.#game = view.game;
      this.#shapes = shapesOf(view.game);
      this.#count = -1;
      this.#drawn = null;
    }
    if (view.count !== this.#count) {
      this.#count = view.count;
      this.#moveTo(this.#shapes(view.count));
    }
    const time = duration(view.piece_ms);
    setText($('timer'), time);
    $('timer').setAttribute('font-size', time.length > 5 ? 62 : 88);
    const label = view.paused ? t('remote.tapToResume') : pieces(view.count);
    setText($('count'), connected ? label : `${label}, ${t('remote.offline')}`);
    setText($('pause').lastChild, t(view.paused ? 'remote.resume' : 'remote.pause'));
    $('big').classList.toggle('out', view.paused);
  }

  #moveTo(target) {
    cancelAnimationFrame(this.#frame);
    const from = this.#drawn;
    if (!from || calm.matches || document.hidden) { this.#draw(target); return; }
    const started = performance.now();
    const step = now => {
      const u = Math.max(0, Math.min(1, (now - started) / DURATION));
      this.#draw(u < 1 ? blend(from, target, 1 + 2.2 * (u - 1) ** 3 + 1.2 * (u - 1) ** 2) : target);
      if (u < 1) this.#frame = requestAnimationFrame(step);
    };
    this.#frame = requestAnimationFrame(step);
  }

  #draw(shape) {
    this.#drawn = shape;
    const d = outlines(shape);
    for (const id of ['big', 'undo', 'pause']) $(id).firstChild.setAttribute('d', d[id]);
    $('cut').setAttribute('d', d.cut);
  }
}
