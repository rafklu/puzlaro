/* The remote screen: a jigsaw with three buttons. Motion as in docs/remote-model.html. */
import { duration, pieces, t } from '/i18n.js';
import { blend, layoutFor, neighboursOf, outlines, shapesOf } from '/shape.js';

const $ = id => document.getElementById(id);
const calm = matchMedia('(prefers-reduced-motion: reduce)');
const DURATION = 300;
const HALF_TURN = 130; // as in app.css
// Around the big piece: left or right, above or below.
const PLACES = { undo: [-1, -1], role: [-1, -1], finish: [-1, 1], pause: [1, 1] };
const CODE_SIZE = 204;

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
  #paused = null; // which side of the pieces is up
  #turning = false;
  #code = null; // address of the QR code picture
  #layout = layoutFor(360, 640);

  /* `actions`: what to do for each piece, by its identifier.
     `onTurned()` asks for a new `show`, once the other side is up. */
  constructor(actions, onTurned) {
    this.onTurned = onTurned;
    for (const [id, action] of Object.entries(actions)) {
      $(id).addEventListener('click', action);
      $(id).addEventListener('keydown', event => {
        if (event.key === 'Enter' && !event.repeat) { event.preventDefault(); action(); }
      });
    }
    setText($('scan'), t('remote.scan'));
    this.label('undo', t('remote.undo'));
    this.label('role', t('role.change'));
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
    if (view.paused !== this.#paused) this.#turn(view.paused);
    if (this.#turning) return; // the texts change when the pieces are edge-on
    const time = duration(view.piece_ms);
    setText($('timer'), time);
    $('timer').setAttribute('font-size', { 4: 100, 5: 88 }[time.length] ?? 62);
    const label = view.paused ? t('remote.tapToResume') : pieces(view.count);
    setText($('count'), connected ? label : `${label}, ${t('remote.offline')}`);
    this.label('pause', t(view.paused ? 'remote.resume' : 'remote.pause'));
    $('big').setAttribute('aria-label', t(view.paused ? 'remote.tapToResume' : 'remote.piece'));
    const showsCode = view.paused && Boolean(this.#code);
    for (const id of ['code', 'scan']) $(id).toggleAttribute('hidden', !showsCode);
    for (const id of ['timer', 'count']) $(id).toggleAttribute('hidden', showsCode);
  }

  /* A pause shows the backs of the pieces, with other buttons on them. */
  #turn(paused) {
    const first = this.#paused === null;
    this.#paused = paused;
    const swap = () => {
      this.#turning = false;
      $('jigsaw').classList.toggle('back', this.#paused);
      $('undo').toggleAttribute('hidden', this.#paused);
      for (const id of ['role', 'finish']) $(id).toggleAttribute('hidden', !this.#paused);
      // New buttons must first be laid out edge-on, or they would appear without turning.
      $('jigsaw').getBoundingClientRect();
      $('jigsaw').classList.remove('turning');
    };
    if (first || calm.matches || document.hidden) { swap(); return; }
    if (this.#turning) return; // the running turn ends on the newest side
    this.#turning = true;
    $('jigsaw').classList.add('turning');
    setTimeout(() => { swap(); this.onTurned(); }, HALF_TURN);
  }

  /* Two words go in two lines, because the tabs of a piece may take up its sides. */
  label(id, text) {
    const label = $(id).querySelector('text');
    if (label.dataset.text === text) return;
    label.dataset.text = text;
    $(id).setAttribute('aria-label', text);
    const cut = text.lastIndexOf(' ');
    const lines = cut < 0 ? [text] : [text.slice(0, cut), text.slice(cut + 1)];
    label.replaceChildren(...lines.map((line, i) => {
      const span = document.createElementNS('http://www.w3.org/2000/svg', 'tspan');
      span.textContent = line;
      span.dataset.shift = lines.length === 1 ? 8 : i * 27 - 5;
      return span;
    }));
    this.#place(id);
  }

  /* The code for guests, shown on the big piece in a pause. Without it the timer stays there. */
  setCode(code) {
    this.#code = code;
    if (code && $('code').getAttribute('href') !== code) $('code').setAttribute('href', code);
  }

  #place(id) {
    const { middle, centre, size } = this.#layout;
    const [column, row] = PLACES[id];
    const [x, y] = [middle + column * size / 2, centre + row * 1.5 * size];
    for (const span of $(id).querySelectorAll('tspan')) {
      span.setAttribute('x', x);
      span.setAttribute('y', y + Number(span.dataset.shift));
    }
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
    place($('code'), middle - CODE_SIZE / 2, centre - 118);
    place($('scan'), middle, centre + 112);
    for (const id of Object.keys(PLACES)) {
      this.#place(id);
      const [column, row] = PLACES[id];
      $(id).style.transformOrigin = `${middle + column * size / 2}px ${centre + row * 1.5 * size}px`;
    }
    // The seams of the big button are gone after a tenth of its width.
    $('fade').setAttribute('gradientTransform', `translate(${middle} ${centre}) scale(${size})`);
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
    for (const id of ['big', 'undo', 'finish', 'pause']) $(id).firstChild.setAttribute('d', d[id]);
    $('role').firstChild.setAttribute('d', d.undo);
    $('seams').setAttribute('d', d.seams);
    $('cut').setAttribute('d', d.around);
  }
}
