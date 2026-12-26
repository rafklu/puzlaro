/* A photo on four joined pieces. Texts never lie on it as it is, because nobody knows what colours
   it has. There are two ways: a bar of one colour below the photo, or the whole photo under a blue
   tint. The tint multiplies the colours, so nothing is lighter than the blue piece itself, and
   white text is at least as readable as there. The photo is faded first, so that a dark one also
   stays blue. */
import { create, set, setText } from '/svg.js';

const EDGE = 185; // reaches behind the tabs
const LINE = 3;
const BAR = 13; // height of the progress bar
let covers = 0;

export class Cover {
  #clip = create('path');
  #inside;
  #image = create('image', { preserveAspectRatio: 'xMidYMid slice' });
  #paper = create('rect', { class: 'paper', width: 2 * EDGE, height: 2 * EDGE });
  #tint = create('rect', { class: 'tint', width: 2 * EDGE, height: 2 * EDGE });
  #band = create('rect', { class: 'band' });
  #rest = create('rect', { class: 'rest', height: BAR });
  #done = create('rect', { class: 'done', height: BAR });
  #lines = create('path', { class: 'line' });
  #texts = [];
  #shown = null;

  /* Draws in `group`, below its other elements. */
  constructor(group) {
    const id = `cover-${covers += 1}`;
    const clip = create('clipPath', { id });
    clip.append(this.#clip);
    this.#inside = create('g', { 'clip-path': `url(#${id})` });
    this.#inside.append(this.#paper, this.#image, this.#tint, this.#band, this.#rest, this.#done, this.#lines);
    this.group = create('g', { class: 'cover' });
    this.group.append(clip, this.#inside);
    group.prepend(this.group);
  }

  /* href      the photo, or null when the live picture is under the board
     tone      'blue' or 'back', the colour of the bar
     lines     one or two texts: [{ id, text, size }]. Without them the photo is a tinted background
     progress  from 0 to 1, or undefined */
  show(cover) {
    this.group.toggleAttribute('hidden', !cover);
    this.#shown = cover;
    if (!cover) return;
    set(this.group, 'class', `cover on-${cover.tone}`);
    const background = !cover.lines.length;
    for (const part of [this.#paper, this.#tint]) part.toggleAttribute('hidden', !background);
    set(this.#image, 'class', background ? 'faded' : null);
    for (const part of [this.#band, this.#lines]) part.toggleAttribute('hidden', background);
    this.#image.toggleAttribute('hidden', !cover.href);
    if (cover.href) set(this.#image, 'href', cover.href);
    while (this.#texts.length > cover.lines.length) this.#texts.pop().remove();
    while (this.#texts.length < cover.lines.length) {
      this.#texts.push(create('text'));
      this.group.append(this.#texts.at(-1));
    }
    cover.lines.forEach(({ id, text, size }, i) => {
      set(this.#texts[i], 'id', id);
      set(this.#texts[i], 'font-size', size);
      setText(this.#texts[i], text);
    });
  }

  /* `x`, `y`: the middle of the four pieces, `outline`: their shape. */
  place(x, y, outline) {
    if (!this.#shown) return;
    const { lines, progress } = this.#shown;
    const top = y + (!lines.length ? EDGE : lines.length === 1 ? 78 : 54);
    const bar = progress === undefined ? 0 : BAR;
    const at = (element, values) => { for (const [name, value] of Object.entries(values)) set(element, name, value); };
    set(this.#clip, 'd', outline);
    at(this.#image, { x: x - EDGE, y: y - EDGE, width: 2 * EDGE, height: top - y + EDGE });
    for (const part of [this.#paper, this.#tint]) at(part, { x: x - EDGE, y: y - EDGE });
    at(this.#band, { x: x - EDGE, y: top, width: 2 * EDGE, height: y + EDGE - top });
    for (const part of [this.#rest, this.#done]) part.toggleAttribute('hidden', !bar);
    at(this.#rest, { x: x - EDGE, y: top, width: 2 * EDGE });
    // The pieces are 300 wide, the rest is under the tabs.
    if (bar) at(this.#done, { x: x - EDGE, y: top, width: EDGE - 150 + 300 * Math.min(1, progress) });
    const line = height => `M${x - EDGE} ${height}h${2 * EDGE}`;
    set(this.#lines, 'd', line(top) + (bar ? line(top + bar) : ''));
    set(this.#lines, 'stroke-width', LINE);
    this.#texts.forEach((text, i) => at(text, {
      x, y: top + (lines.length === 1 ? 36 : bar ? 39 : 32) + i * (bar ? 25 : 28),
    }));
  }
}
