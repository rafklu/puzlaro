/* A double tap is one tap. The second half of it lands on whatever has just appeared under the
   finger, and could start a game, end it or take back a piece. So just after the screen has changed
   a tap in the same place as the one before does nothing. */
const TOGETHER = 500;
const FINGER = 40;

let changedAt = -Infinity;
let last = null;

/* To be called when the buttons mean something else than before. */
export function screenChanged() { changedAt = performance.now(); }

addEventListener('click', event => {
  const { clientX: x, clientY: y } = event;
  const again = last && Math.hypot(x - last.x, y - last.y) < FINGER;
  last = { x, y };
  if (!again || performance.now() - changedAt > TOGETHER) return;
  event.stopPropagation();
  event.preventDefault();
}, true);
