/* What lies on the pieces of the jigsaw. All the states are listed in the table "Screens and
   states" in docs/SPEC.md, and a test compares this file with it: change both together.

   First every device chooses its role, then somebody starts the game. Before the start and
   during the game every role has the same screen, see `game`. A role decides only whether the
   device counts pieces, whether there is a live picture under the big piece, and what small
   note it adds. */
import { cameras, duration, pace, photos, pieces, t } from '/i18n.js';

/* Two short lines instead of one long, because tabs of the neighbours may take up the sides. */
function halves(text) {
  const spaces = [...text.matchAll(/ /g)].map(match => match.index);
  if (!spaces.length) return [text];
  const cut = spaces.reduce((best, i) =>
    (Math.abs(i - text.length / 2) <= Math.abs(best - text.length / 2) ? i : best));
  return [text.slice(0, cut), text.slice(cut + 1)];
}

function corner(id, place, text, press, tone = 'yellow') {
  const parts = halves(text);
  const longest = Math.max(...parts.map(part => part.length));
  const size = longest > 9 ? 17 : longest > 8 ? 19 : 21;
  const lines = parts.map((part, i) => ({
    text: part, size, dy: parts.length === 1 ? 8 : i * 27 - 5,
  }));
  return { id, place, tone, lines, label: text, press };
}

const heading = text => ({ text, size: 22, dy: -56 });

/* A piece is missing from the jigsaw: something the game needs is gone. One warning at a time,
   because without a connection nothing is known about the camera. */
function warnings({ view, connected }) {
  const missing = (id, text) => [corner(id, 'topRight', text, undefined, 'hole')];
  if (!connected) return missing('offline', t('app.noConnection'));
  return view?.camera?.lost ? missing('no-camera', t('camera.lost')) : [];
}

// Screens outside a game

export function connecting() {
  return [{
    id: 'connecting', place: 'big', tone: 'blue',
    lines: [{ text: t('app.title'), size: 58, dy: 12 }, { text: t('app.connecting'), size: 20, dy: 52 }],
  }];
}

/* The first screen. `view` is the game that is on, otherwise the last one or null. */
export function choice({ view, connected, onRole, onProbe }) {
  const running = view?.status === 'open';
  return [
    {
      id: 'join-remote', place: 'big', tone: 'blue', label: t('join.remote'), press: () => onRole('remote'),
      lines: [
        heading(t(running ? 'join.title' : 'app.title')),
        { text: t('join.remote'), size: 64, dy: 18 },
        ...(running ? [{ text: pieces(view.count), size: 20, dy: 58 }] : lastResult(view)),
      ],
    },
    corner('probe', 'topLeft', t('app.probe'), onProbe),
    corner('join-camera', 'bottomLeft', t('join.camera'), () => onRole('camera')),
    corner('join-display', 'bottomRight', t('join.display'), () => onRole('display')),
    ...warnings({ view: running ? view : null, connected }),
  ];
}

function lastResult(view) {
  if (!view) return [];
  const result = t('start.result', { count: pieces(view.count), time: duration(view.total_ms) });
  return [{ text: t('start.last'), size: 18, dy: 58 }, { id: 'last', text: result, size: 18, dy: 82 }];
}

/* A number with a word below it, not a button. */
function counter(id, text) {
  const [number, word] = text.split(' ');
  return {
    id, place: 'bottomLeft', tone: 'none', label: text,
    lines: [{ id: `${id}-count`, text: number, size: 34, dy: 8 }, { id: `${id}-word`, text: word, size: 17, dy: 32 }],
  };
}

// The game, the same for every role. `before`: the role is chosen, but the game has not started.

export const remote = state => game(state, { counts: true });

/* Counts pieces only when it has a way to do it: now the space bar of a laptop, later the voice
   commands. */
export const camera = state => game(state, {
  counts: state.counts,
  picture: true,
  note: () => ({ id: 'photos', text: photos(state.view.photos) + (state.waiting > 1 ? `, ${t('camera.queue', { n: state.waiting })}` : '') }),
});

export const display = state => game({ ...state, keys: false }, {
  watching: true,
  note: () => ({ id: 'total', text: t('display.total', { time: duration(state.view.total_ms) }) }),
});

function game(state, { counts = false, picture = false, watching = false, note }) {
  const { view, before, camera: { working, problem } = {} } = state;
  const pause = !before && view.paused;
  const middle = before ? middleBefore(state, watching)
    : pause ? middleOfPause(state, counts) : middleOfGame(state, counts, note?.());
  Object.assign(middle, { id: 'big', place: 'big', tone: pause ? 'back' : 'blue' });
  if (watching && !before && !pause) browse(middle, state);
  if (picture && working) {
    middle.tone = 'window';
    for (const line of middle.lines) line.over = true;
  } else if (picture && !pause) {
    Object.assign(middle, middleWithoutPicture(problem, state.onRetry));
  }
  const corners = before ? cornersBefore(state, watching)
    : pause ? cornersOfPause(state, counts) : cornersOfGame(state, counts, watching);
  return [middle, ...corners];
}

/* Every role but the display can start the game. A camera shows its picture now, so there is time
   to aim it. */
function middleBefore({ view, connected, starting, onPlay }, watching) {
  if (watching) {
    const text = t('start.waiting');
    return { label: text, lines: halves(text).map((part, i) => ({ id: i ? undefined : 'waiting', text: part, size: 40, dy: i * 46 - 8 })) };
  }
  return {
    label: t('start.play'), press: onPlay, disabled: !connected || starting,
    lines: [{ text: t('start.play'), size: 46, dy: 12 }, ...lastResult(view)],
  };
}

function cornersBefore({ view, connected, starting, cameras: ready, onRole, onReturn }, watching) {
  const screen = [corner('role', 'topLeft', t('role.change'), onRole), ...warnings({ connected })];
  if (ready) screen.push(counter('cameras', cameras(ready)));
  if (view?.status === 'idle' && !watching) {
    screen.push({ ...corner('return', 'bottomRight', t('start.return'), onReturn), disabled: !connected || starting });
  }
  return screen;
}

function cornersOfGame(state, counts, watching) {
  const screen = warnings(state);
  if (counts) {
    screen.push(
      corner('undo', 'topLeft', t('remote.undo'), state.onUndo),
      corner('pause', 'bottomRight', t('remote.pause'), state.onPause),
    );
  } else screen.push(corner('role', 'topLeft', t('role.change'), state.onRole));
  if (watching) {
    const toggle = (id, place, mode, show, hide) => corner(
      id, place, t(state.mode === mode ? hide : show), () => state.onMode(state.mode === mode ? 'time' : mode));
    screen.push(
      toggle('show-stats', 'bottomLeft', 'stats', 'display.showStats', 'display.hideStats'),
      toggle('show-code', 'bottomRight', 'code', 'display.showCode', 'display.hideCode'),
    );
  }
  return screen;
}

function cornersOfPause({ view, sure, onRole, onFinish, onPause }, counts) {
  const screen = [corner('role', 'topLeft', t('role.change'), onRole, 'back'), counter('status', pieces(view.count))];
  if (counts) {
    screen.push(
      corner('finish', 'topRight', t(sure ? 'game.finishSure' : 'game.finish'), onFinish, sure ? 'red' : 'back'),
      corner('pause', 'bottomRight', t('remote.resume'), onPause), // yellow: the way back to the game
    );
  } else screen.push(corner('pause', 'bottomRight', t('remote.pause'), undefined, 'none'));
  return screen;
}

/* `keys`: tell about the space bar, on a computer where nobody has used it yet. */
function middleOfGame({ view, keys, onPiece }, counts, note) {
  const time = duration(view.piece_ms);
  const lines = [
    { id: 'timer', text: time, size: { 4: 100, 5: 80, 7: 60 }[time.length] ?? 52, dy: 22 },
    { id: 'count', text: pieces(view.count), size: 20, dy: 58 },
  ];
  if (note) lines.push({ ...note, size: 17, dy: 84 });
  if (keys) lines.push({ id: 'keys', text: t('remote.space'), size: 17, dy: note ? 108 : 84 });
  return { label: t(counts ? 'remote.piece' : 'game.state'), press: counts ? onPiece : undefined, lines };
}

function middleOfPause(state, counts) {
  const { connected, invitation: { code, editable }, onPause } = state;
  if (connected) return code || editable ? invitationForGuests(state) : { lines: [] };
  // Guests cannot join while the brain is out of reach.
  const lines = [{ id: 'no-connection', text: t('app.noConnection'), size: 20, dy: counts ? 22 : 7 }];
  if (!counts) return { label: t('app.noConnection'), lines };
  return {
    label: t('remote.tapToResume'), press: onPause,
    lines: [{ text: t('remote.tapToResume'), size: 20, dy: -8 }, ...lines],
  };
}

/* The QR code. Only the computer with the container, opened as localhost, may not know its
   address: then it asks for it, and later it can correct it. */
function invitationForGuests({ invitation: { url, code, editable }, onAddress }) {
  if (!code) {
    const text = t('guest.missing');
    return { label: text, press: onAddress, lines: halves(text).map((part, i) => ({ text: part, size: 26, dy: i * 34 - 8 })) };
  }
  return {
    label: t(editable ? 'guest.change' : 'guest.qr'),
    press: editable ? onAddress : undefined,
    image: { id: 'code', href: code, size: 204, dy: -118 },
    lines: [{ id: 'scan', text: editable ? new URL(url).host : t('remote.scan'), size: 19, dy: 112 }],
  };
}

/* `problem` says why there is no live picture. Without one the phone is still asking. */
function middleWithoutPicture(problem, onRetry) {
  const text = t(problem ? `camera.${problem}` : 'camera.opening');
  return {
    tone: 'blue', label: text, press: problem ? onRetry : undefined, image: undefined,
    lines: [
      { text: t('camera.title'), size: 54, dy: -4 },
      { id: 'camera-problem', text, size: 20, dy: 34 },
      ...(problem ? [{ text: t('camera.retry'), size: 18, dy: 62 }] : []),
    ],
  };
}

/* The display can show something else in the middle: `mode` is 'time', 'stats' or 'code'. */
function browse(middle, state) {
  if (state.mode === 'stats') Object.assign(middle, { label: t('display.showStats'), lines: statistics(state.view.stats) });
  if (state.mode !== 'code') return;
  if (state.connected) Object.assign(middle, invitationForGuests(state));
  else middle.lines = [{ id: 'no-connection', text: t('app.noConnection'), size: 26, dy: 9 }];
}

/* Four numbers about the whole team, one on each of the four joined pieces. */
function statistics(stats) {
  if (!stats) return halves(t('stats.soon')).map((text, i) => ({ text, size: 20, dy: i * 28 - 6 }));
  const places = [[-68, -84], [68, -84], [-68, 62], [68, 62]];
  const values = [
    ['average', pace(stats.average_ms)], ['fastest', pace(stats.fastest_ms)],
    ['longest', pace(stats.longest_ms)], ['recent', stats.recent],
  ];
  return values.flatMap(([name, value], i) => {
    const [dx, dy] = places[i];
    return [
      { id: `stats-${name}`, text: String(value), size: 28, dx, dy },
      ...halves(t(`stats.${name}`)).map((text, line) => ({ text, size: 16, dx, dy: dy + 24 + line * 19 })),
    ];
  });
}
