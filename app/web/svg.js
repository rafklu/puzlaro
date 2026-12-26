/* Small helpers for drawing. They touch the page only when something has changed. */
const SVG = 'http://www.w3.org/2000/svg';

export function setText(element, text) {
  if (element.textContent !== text) element.textContent = text;
}

/* Changes an attribute only when needed. `null` removes it. */
export function set(element, name, value) {
  if (value === null || value === undefined) element.removeAttribute(name);
  else if (element.getAttribute(name) !== String(value)) element.setAttribute(name, value);
}

export function create(tag, attributes = {}) {
  const element = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) set(element, name, value);
  return element;
}

/* Makes a group of elements a button that works with a finger, a mouse and a keyboard. */
export function pressable(group, press) {
  group.addEventListener('click', press);
  group.addEventListener('keydown', event => {
    if (event.key === 'Enter' && !event.repeat) { event.preventDefault(); press(); }
  });
}

const ruler = document.createElement('canvas').getContext('2d');

/* Names of puzzles have any length. A long one gets smaller letters, down to `least`, and then
   three dots at the end. */
export function fitted(text, size, width, least = 17) {
  const widthOf = (some, height) => {
    ruler.font = `500 ${height}px Rubik, system-ui, sans-serif`;
    return ruler.measureText(some).width;
  };
  const fitting = Math.max(least, Math.min(size, Math.floor(size * width / widthOf(text, size))));
  let short = text;
  while (widthOf(short, fitting) > width) short = `${short.replace(/\.{3}$/, '').slice(0, -1).trimEnd()}...`;
  return { text: short, size: fitting };
}
