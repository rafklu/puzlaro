/* The remote screen: a jigsaw with three buttons. Motion as in docs/remote-model.html. */
import { duration, pieces, t } from '/i18n.js';
import { blend, layoutFor, neighboursOf, outlines, shapesOf } from '/shape.js';

const $ = id => document.getElementById(id);
const calm = matchMedia('(prefers-reduced-motion: reduce)');
const DURATION = 300;

export function setText(element, text) {
  if (element.textContent !== text) element.textContent = text;
}

export class Remote {
  #game = null;
  #shapes = null;
  #neighbours = null;
  #count = -1;
  #drawn = null;
  #frame = 0;
  #layout = layoutFor(360, 640);

  constructor({ onPiece, onUndo, onPause }) {
    for (const [id, action] of [['big', onPiece], ['undo', onUndo], ['pause', onPause]]) {
      $(id).addEventListener('click', action);
      $(id).addEventListener('keydown', event => {
        if (event.key === 'Enter' && !event.repeat) { event.preventDefault(); action(); }
      });
    }
    $('big').setAttribute('aria-label', t('remote.piece'));
    setText($('undo').lastChild, t('remote.undo'));
    new ResizeObserver(() => this.#fit()).observe($('jigsaw'));
  }

  show(view, connected) {
    if (view.game !== this.#game) {
      this.#game = view.game;
      this.#shapes = shapesOf(view.game);
      this.#neighbours = neighboursOf(view.game);
      this.#count = -1;
      this.#drawn = null;
    }
    if (view.count !== this.#count) {
      this.#count = view.count;
      this.#moveTo(this.#shapes(view.count));
    }
    const time = duration(view.piece_ms);
    setText($('timer'), time);
    $('timer').setAttribute('font-size', { 4: 100, 5: 88 }[time.length] ?? 62);
    const label = view.paused ? t('remote.tapToResume') : pieces(view.count);
    setText($('count'), connected ? label : `${label}, ${t('remote.offline')}`);
    setText($('pause').lastChild, t(view.paused ? 'remote.resume' : 'remote.pause'));
    $('big').classList.toggle('out', view.paused);
  }

  /* The jigsaw fills the whole screen, whatever its proportions. */
  #fit() {
    const { clientWidth, clientHeight } = $('jigsaw');
    if (!clientWidth || !clientHeight) return;
    const layout = this.#layout = layoutFor(clientWidth, clientHeight);
    const { width, height, middle, centre, size } = layout;
    $('jigsaw').setAttribute('viewBox', `0 0 ${width} ${height}`);
    const place = (element, x, y) => { element.setAttribute('x', x); element.setAttribute('y', y); };
    place($('timer'), middle, centre + 22);
    place($('count'), middle, centre + 58);
    place($('undo').lastChild, middle - size / 2, centre - 1.5 * size + 9);
    place($('pause').lastChild, middle + size / 2, centre + 1.5 * size + 9);
    // The seams of the big button fade out before they reach the text, which is wider than tall.
    $('fade').setAttribute('gradientTransform', `translate(${middle} ${centre}) scale(${size * 1.15} ${size * .78})`);
    $('big').style.transformOrigin = `${middle}px ${centre}px`;
    if (this.#drawn) this.#draw(this.#drawn);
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
    const d = outlines(shape, this.#layout, this.#neighbours);
    for (const id of ['big', 'undo', 'pause']) $(id).firstChild.setAttribute('d', d[id]);
    $('seams').setAttribute('d', d.seams);
    $('cut').setAttribute('d', d.around);
  }
}
