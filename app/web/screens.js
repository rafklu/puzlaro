/* What lies on the pieces of the jigsaw. All the states are listed in the table "Screens and
   states" in docs/SPEC.md, and a test compares this file with it: change both together.

   First every device chooses its role, then somebody starts the game. Before the start and
   during the game every role has the same screen, see `game`. A role decides only whether the
   device counts pieces, whether there is a live picture under the big piece, and what small
   note it adds.

   The shelf is a set of pages that a device opens instead of the choice of roles. */
import { cameras, day, duration, missing, pace, photos, pieces, solved, t } from '/i18n.js';
import { boxOf, resultOf } from '/shelf.js';
import { fitted } from '/svg.js';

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
  // The tabs of the neighbours leave less room for longer words.
  const size = /^\d+$/.test(text) ? 29 : longest > 10 ? 15 : longest > 7 ? 17 : 21;
  const lines = parts.map((part, i) => ({
    text: part, size, dy: parts.length === 1 ? 8 : i * 27 - 5,
  }));
  return { id, place, tone, lines, label: text, press };
}

const WIDE = 240; // room for a text on the big piece, between the tabs, also with an outline
const QUARTER = 122; // and on one of its four pieces
const TALL = 222; // from the first to the last line

const heading = text => ({ ...fitted(text, 22, WIDE), dy: -56 });

const nameOf = puzzle => puzzle.name || (puzzle.size ? pieces(puzzle.size) : t('puzzle.unnamed'));

/* Next to the result of a game the number alone would look like the number of placed pieces. */
const titleOf = puzzle => (puzzle.name || !puzzle.size ? nameOf(puzzle) : t('puzzle.sized', { count: pieces(puzzle.size) }));

/* A piece is missing from the jigsaw: something the game needs is gone. One warning at a time,
   because without a connection nothing is known about the camera. */
function warnings({ view, connected }) {
  const missing = (id, text) => [corner(id, 'topRight', text, undefined, 'hole')];
  if (!connected) return missing('offline', t('app.noConnection'));
  return view?.camera?.lost ? missing('no-camera', t('camera.lost')) : [];
}

/* The way back: always here, always the same, always one level up. */
const back = onBack => ({
  ...corner('back', 'topLeft', t('app.back'), onBack, 'back'),
});

/* The box, otherwise what we made: it looks the same. */
const photoOf = puzzle => boxOf(puzzle) ?? resultOf(puzzle.games?.find(game => game.result));

/* The photo under the blue tint, behind the texts about the puzzle. */
const background = puzzle => (photoOf(puzzle)
  ? { tone: 'picture', cover: { href: photoOf(puzzle), tone: 'blue', lines: [] } } : { tone: 'blue', cover: undefined });

/* How much is done, otherwise how much there is to do. */
function howMuch({ name, size, placed }) {
  if (placed) return size ? t('puzzle.now', { n: placed, size }) : t('puzzle.nowUnknown', { count: pieces(placed) });
  return name && size ? pieces(size) : '';
}

/* The middle of every screen before a game when the puzzle is known. The small line says what a
   tap does or what we wait for, the big one is the name. */
function aboutPuzzle(puzzle, action, note = howMuch(puzzle)) {
  const name = nameOf(puzzle);
  const whole = fitted(name, 50, WIDE, 30);
  const rows = whole.text === name ? [whole] : halves(name).map(part => fitted(part, 34, WIDE, 20));
  const lines = rows.map((row, i) => ({ ...row, id: i ? undefined : 'next', dy: rows.length === 1 ? 12 : i * 40 - 6 }));
  if (note) lines.push({ ...fitted(note, 20, WIDE), dy: lines.at(-1).dy + 40 });
  return { label: `${action}: ${name}`, ...background(puzzle), lines: [{ id: 'action', text: action, size: 24, dy: -52 }, ...lines] };
}

// Screens outside a game

export function connecting() {
  return [{
    id: 'connecting', place: 'big', tone: 'blue',
    lines: [{ text: t('app.title'), size: 58, dy: 12 }, { text: t('app.connecting'), size: 20, dy: 52 }],
  }];
}

/* The first screen. `view` is the game that is on, otherwise the last one or null. */
export function choice({ view, connected, nextPuzzle, onRole, onShelf }) {
  const running = view?.status === 'open';
  const puzzle = running ? view.puzzle : nextPuzzle;
  const middle = puzzle
    ? aboutPuzzle(puzzle, t('join.remote'), running ? `${t('join.title')}, ${pieces(view.count)}` : undefined)
    : {
      tone: 'blue', label: t('join.remote'),
      lines: [
        heading(t(running ? 'join.title' : 'app.title')),
        { ...fitted(t('join.remote'), 64, WIDE), dy: 18 },
        ...(running ? [{ text: pieces(view.count), size: 20, dy: 58 }] : lastResult(view)),
      ],
    };
  return [
    { id: 'join-remote', place: 'big', press: () => onRole('remote'), ...middle },
    corner('join-camera', 'bottomLeft', t('join.camera'), () => onRole('camera')),
    corner('join-display', 'bottomRight', t('join.display'), () => onRole('display')),
    ...orWarning(corner('shelf', 'topRight', t('shelf.open'), onShelf), { view: running ? view : null, connected }),
  ];
}

/* A warning takes the place of a button that matters less at that moment. */
function orWarning(piece, state) {
  const found = warnings(state);
  return found.length ? found : [piece];
}

function lastResult(view) {
  if (!view) return [];
  const result = t('start.result', { count: pieces(view.count), time: duration(view.total_ms) });
  const about = view.puzzle ? `${t('start.last')} ${titleOf(view.puzzle)}` : t('start.last');
  return [{ id: 'about', ...fitted(about, 18, WIDE), dy: 58 }, { id: 'last', text: result, size: 18, dy: 82 }];
}

/* Can this phone play with this server? The results lie as the statistics of a game. */
export function probe({ results, asking, watching, onBack, onTrust, onCamera, onSound, onHeard }) {
  const screen = [back(onBack)];
  if (asking) {
    const answers = [['topRight', 2], ['bottomLeft', 1], ['bottomRight', 0]];
    return [
      { id: 'big', place: 'big', tone: 'blue', label: t('probe.soundQuestion'),
        lines: halves(t('probe.soundQuestion')).map((text, i) => ({ text, size: 25, dy: i * 34 - 6 })) },
      ...screen, ...answers.map(([place, heard]) => corner(`heard-${heard}`, place, t(`probe.sound${heard}`), () => onHeard(heard))),
    ];
  }
  const places = { websocket: [-68, -84], sse: [68, -84], camera: [-68, 62], sound: [68, 62] };
  const middle = watching ? {
    tone: 'window', label: t('name.camera'),
    cover: { href: null, tone: 'blue', lines: [{ text: `${t('name.camera')}: ${t(`status.${results.camera.status}`)}`, size: 25 }, { text: results.camera.detail || t('status.running'), size: 18 }] },
  } : {
    tone: 'blue', label: t('probe.title'),
    lines: Object.entries(places).flatMap(([name, [dx, dy]]) => {
      const { status, detail } = results[name];
      const rows = detail.length > 14 ? halves(detail) : [detail];
      return [
        { id: `probe-${name}`, ...fitted(t(`status.${status}`), 24, QUARTER), dx, dy },
        { text: t(`name.${name}`), size: 16, dx, dy: dy + 24 },
        ...rows.map((text, i) => ({ ...fitted(text, 15, QUARTER, 13), dx, dy: dy + 45 + i * 18 })),
      ];
    }),
  };
  return [
    { id: 'big', place: 'big', ...middle }, ...screen,
    corner('trust', 'topRight', t('probe.trust'), onTrust),
    corner('try-camera', 'bottomLeft', t('probe.camera'), onCamera),
    corner('try-sound', 'bottomRight', t('probe.sound'), onSound),
  ];
}

/* A number with a word below it, not a button. */
function counter(id, text) {
  const [number, word] = text.split(' ');
  return {
    id, place: 'bottomLeft', tone: 'none', label: text,
    lines: [{ id: `${id}-count`, text: number, size: 34, dy: 8 }, { id: `${id}-word`, text: word, size: 17, dy: 32 }],
  };
}

// The shelf

/* Blue is what we have solved, as the big piece of the game. The state is also said in words. */
function stateOf(puzzle) {
  const count = puzzle.size ? pieces(puzzle.size) : '';
  const together = state => (puzzle.name && count ? t('puzzle.with', { count, state: state.toLowerCase() }) : state);
  if (puzzle.given) return { tone: 'blue', text: together(t('puzzle.given')) };
  if (puzzle.state === 'done') return { tone: 'blue', progress: 1, text: together(t('puzzle.done')) };
  if (puzzle.state === 'todo') return { tone: 'blue', text: (puzzle.name && count) || t('puzzle.todo') };
  return {
    tone: 'blue',
    progress: puzzle.size ? puzzle.placed / puzzle.size : undefined,
    text: puzzle.size ? t('puzzle.now', { n: puzzle.placed, size: puzzle.size })
      : t('puzzle.nowUnknown', { count: pieces(puzzle.placed) }),
  };
}

function coverOf(puzzle) {
  const { tone, progress, text } = stateOf(puzzle);
  return {
    href: photoOf(puzzle), tone, progress,
    lines: [
      fitted(nameOf(puzzle), 25, WIDE), fitted(text, 19, WIDE),
    ],
  };
}

/* `puzzles` is null until the brain has sent them. */
export function shelf({ puzzles, connected, onBack, onAdd, onPuzzle }) {
  const corners = [
    back(onBack),
    ...orWarning(corner('add', 'topRight', t('shelf.add'), onAdd), { connected }),
  ];
  if (!puzzles?.length) {
    const text = t(puzzles ? 'shelf.first' : 'shelf.loading');
    const lines = halves(text).map((part, i) => ({ text: part, size: 32, dy: i * 40 - 8 }));
    return [...corners, { id: 'empty', place: 'big', tone: 'blue', lines, label: text, press: puzzles && connected ? onAdd : undefined }];
  }
  return [...corners, ...puzzles.map(puzzle => ({
    id: `puzzle-${puzzle.id}`, place: 'item', tone: 'picture', cover: coverOf(puzzle),
    label: `${nameOf(puzzle)}, ${stateOf(puzzle).text}`, press: () => onPuzzle(puzzle.id),
  }))];
}

/* The way into the game is at the bottom right, as everywhere. */
const isOn = (puzzle, view) => view?.status === 'open' && view.puzzle?.id === puzzle.id;

function cornersOfPuzzle({ puzzle, view, nextPuzzle, connected, onBack, onPlay, onUnchoose }, deeper, rare) {
  const screen = [back(onBack), deeper, ...(rare ? orWarning(rare, { connected }) : warnings({ connected }))];
  const chosen = view?.status !== 'open' && nextPuzzle?.id === puzzle.id;
  if (isOn(puzzle, view)) screen.push(corner('playing', 'bottomRight', t('puzzle.playing'), undefined, 'none'));
  else screen.push({ ...corner('play', 'bottomRight', t(chosen ? 'puzzle.notThis' : 'puzzle.this'), chosen ? onUnchoose : onPlay), disabled: !connected });
  return screen;
}

export function card(state) {
  const { puzzle, view, onDetails, onResult } = state;
  // What we made, after at least one game with it.
  const taken = puzzle.games.some(game => game.result);
  const result = puzzle.games.length && !isOn(puzzle, view) ? corner('result', 'topRight', wayToResult(taken), onResult) : undefined;
  return [
    { id: 'big', place: 'big', tone: 'picture', cover: coverOf(puzzle), label: `${nameOf(puzzle)}, ${stateOf(puzzle).text}`, press: onDetails },
    ...cornersOfPuzzle(state, corner('details', 'bottomLeft', t('puzzle.details'), onDetails), result),
  ];
}

/* What the card has no room for. */
export function details(state) {
  const { puzzle, view, sure, connected, onEdit, onReset } = state;
  // A game that is on has to end first, so that nobody loses it.
  const reset = (puzzle.state !== 'todo' && !isOn(puzzle, view))
    ? corner('reset', 'topRight', t(sure ? 'game.finishSure' : 'puzzle.reset'), onReset, sure ? 'red' : 'back') : undefined;
  return [
    { id: 'big', place: 'big', label: nameOf(puzzle), ...background(puzzle), lines: sure && reset ? questionOfReset(puzzle) : factsAbout(puzzle) },
    ...cornersOfPuzzle(state, { ...corner('edit', 'bottomLeft', t('puzzle.edit'), onEdit), disabled: !connected }, reset),
  ];
}

/* Before the second tap it is clear what will be gone. */
function questionOfReset(puzzle) {
  const gone = puzzle.state === 'now' ? t('reset.attempt', { count: pieces(puzzle.placed) })
    : t('reset.all', { times: solved(puzzle.times).toLowerCase() });
  return [
    { id: 'question', ...fitted(t('reset.question'), 27, WIDE), dy: -36 },
    { ...fitted(gone, 19, WIDE), dy: 6 },
    ...halves(t('reset.stays')).map((text, i) => ({ ...fitted(text, 17, WIDE), dy: 48 + i * 23 })),
  ];
}

function factsAbout(puzzle) {
  const rows = [];
  const row = (id, text, size, space) => rows.push({ id, ...fitted(text, size, WIDE), space });
  const long = nameOf(puzzle).length > 22;
  (long ? halves(nameOf(puzzle)) : [nameOf(puzzle)]).forEach((part, i) => row(i ? undefined : 'name', part, long ? 20 : 26, long ? 25 : 30));
  if (puzzle.name && puzzle.size) row('size', pieces(puzzle.size), 19, 26);
  if (puzzle.state === 'now') row('state', stateOf({ ...puzzle, given: false }).text, 19, 38);
  if (puzzle.times || puzzle.state === 'todo') row('times', puzzle.times ? solved(puzzle.times) : t('puzzle.todo'), 19, puzzle.state === 'now' ? 26 : 38);
  for (const game of puzzle.games.slice(0, puzzle.missing && puzzle.note ? 1 : 2)) {
    row(undefined, t('puzzle.session', { date: day(game.started_at), count: game.count, time: duration(game.total_ms) }), 17, 25);
  }
  if (puzzle.missing) row('missing', missing(puzzle.missing), 19, 34);
  if (puzzle.given) row('given', t('puzzle.given'), 19, 34);
  if (puzzle.note) row('note', puzzle.note.replace(/\s+/g, ' '), 17, 32);
  if (puzzle.ean) row('ean', t('puzzle.code', { code: puzzle.ean }), 17, 32);
  const height = rows.slice(1).reduce((sum, { space }) => sum + space, 0);
  const closer = Math.min(1, TALL / height); // when there is a lot to say
  let dy = 7 - height * closer / 2;
  return rows.map(({ id, text, size, space }, i) => {
    if (i) dy += space * closer;
    return { id, text, size, dy: Math.round(dy) };
  });
}

/* Adding a puzzle: first the photo of the box, then the number of pieces. When a barcode comes in
   front of the camera, the small line says what we know about it. */
export function photo({ camera: { working, problem }, code, onBack, onTake, onSkip, onRetry }) {
  const note = t({ asking: 'code.asking', unknown: 'code.unknown', failed: 'code.failed' }[code?.state] ?? 'box.how');
  const middle = working ? {
    tone: 'window', label: t('box.take'), press: onTake,
    cover: { href: null, tone: 'blue', lines: [{ text: t('box.take'), size: 26 }, { ...fitted(note, 18, WIDE), id: 'note' }] },
  } : middleWithoutPicture(problem, onRetry);
  return [
    { id: 'big', place: 'big', ...middle },
    back(onBack),
    corner('skip', 'bottomRight', t('box.skip'), onSkip),
  ];
}

/* What the database says about the box. It may be wrong, so somebody has to agree. */
export function found({ draft, busy, connected, onBack, onAccept, onCorrect }) {
  const { name, size: count, url } = draft;
  const title = nameOf(draft);
  const lines = [fitted(title, 25, WIDE), ...(name && count ? [fitted(pieces(count), 19, WIDE)] : [])];
  const middle = url ? { tone: 'picture', cover: { href: url, tone: 'blue', lines } }
    : { tone: 'blue', lines: lines.map((line, i) => ({ ...line, dy: i * 40 + (lines.length > 1 ? -6 : 8) })) };
  return [
    { id: 'big', place: 'big', label: lines.map(({ text }) => text).join(', '), ...middle },
    back(onBack), ...warnings({ connected }),
    { ...corner('correct', 'bottomLeft', t('puzzle.edit'), onCorrect), disabled: busy },
    { ...corner('accept', 'bottomRight', t('shelf.add'), onAccept), disabled: busy },
  ];
}

const USUAL_SIZES = { topRight: 500, bottomLeft: 1000, bottomRight: 1500 };

export function size({ draft, failed, busy, onBack, onSize }) {
  const hint = { id: 'hint', text: t(failed ? 'size.failed' : 'size.other'), size: 17 };
  const question = t('size.question');
  const middle = draft.url
    ? { tone: 'picture', cover: { href: draft.url, tone: 'blue', lines: [{ text: question, size: 26 }, hint] } }
    : { tone: 'blue', lines: [{ text: question, size: 34, dy: 6 }, { ...hint, dy: 44 }] };
  return [
    { id: 'big', place: 'big', label: question, press: () => onSize(null), disabled: busy, ...middle },
    back(onBack),
    ...Object.entries(USUAL_SIZES).map(([place, count]) => (
      { ...corner(`size-${count}`, place, String(count), () => onSize(count)), disabled: busy })),
  ];
}

// What we made, after a game

/* The button says what it does: takes the photo, or shows the one that is there. */
const wayToResult = taken => t(taken ? 'result.see' : 'result.take');

/* From any device, because the one in the hand is the best for it. */
export function shot({ camera: { working, problem }, onBack, onTake, onRetry }) {
  const middle = working ? {
    tone: 'window', label: t('box.take'), press: onTake,
    cover: { href: null, tone: 'blue', lines: [{ text: t('box.take'), size: 26 }, fitted(t('result.how'), 18, WIDE)] },
  } : middleWithoutPicture(problem, onRetry);
  return [{ id: 'big', place: 'big', ...middle }, back(onBack)];
}

/* `made`: { game, count, total_ms, result }, `fresh`: the photo taken here a moment ago. */
export function result({ made, puzzle, fresh, connected, onBack, onAgain }) {
  const title = puzzle ? nameOf(puzzle) : t('result.title');
  const lines = [fitted(title, 25, WIDE), ...(made ? [fitted(t('start.result', { count: pieces(made.count), time: duration(made.total_ms) }), 19, WIDE)] : [])];
  const href = fresh ?? resultOf(made);
  const middle = href ? { tone: 'picture', cover: { href, tone: 'blue', lines } }
    : { tone: 'blue', lines: lines.map((line, i) => ({ ...line, dy: i * 40 - 6 })) };
  return [
    { id: 'big', place: 'big', label: lines.map(({ text }) => text).join(', '), ...middle },
    back(onBack), ...warnings({ connected }), corner('again', 'bottomRight', t('result.again'), onAgain),
  ];
}

// The game, the same for every role. `before`: the role is chosen, but the game has not started.

export const remote = state => game(state, { counts: true });

/* Counts pieces only when it has a way to do it: now the space bar of a laptop, later the voice
   commands. */
export const camera = state => game(state, {
  counts: state.counts,
  picture: true,
  note: () => ({
    id: 'photos',
    text: photos(state.view.photos) + (state.waiting > 1 ? `, ${t('camera.queue', { n: state.waiting })}` : '')
      + (state.markers && state.markers.seen < state.markers.all ? `, ${t('markers.during', state.markers)}` : ''),
  }),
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
  Object.assign(middle, { id: 'big', place: 'big', tone: pause ? 'back' : middle.tone ?? 'blue' });
  if (watching && !before && !pause) browse(middle, state);
  if (picture && working) {
    Object.assign(middle, { tone: 'window', cover: undefined });
    for (const line of middle.lines) line.over = true;
  } else if (picture && !pause) {
    Object.assign(middle, middleWithoutPicture(problem, state.onRetry));
  }
  const corners = before ? cornersBefore(state, watching)
    : pause ? cornersOfPause(state, counts) : cornersOfGame(state, counts, watching);
  return [middle, ...corners];
}

/* Every role but the display can start the game. A camera shows its picture now, so there is time
   to aim it. The number of cameras that are ready is a note, like the number of photos later. */
function middleBefore(state, watching) {
  const middle = watching ? middleOfWaiting(state) : middleOfStart(state);
  const { lowSpace, markers } = state;
  // One note at a time, the one that needs somebody to do something first.
  const note = lowSpace ? ['space', t('space.low')]
    : markers ? ['markers', t('markers.before', markers)] : state.cameras ? ['cameras', cameras(state.cameras)] : null;
  if (note) middle.lines.push({ ...fitted(note[1], 18, WIDE), id: note[0], dy: middle.lines.at(-1).dy + 26 });
  return middle;
}

function middleOfWaiting({ nextPuzzle }) {
  const text = t('start.waiting');
  if (nextPuzzle) return aboutPuzzle(nextPuzzle, text);
  return { label: text, lines: halves(text).map((part, i) => ({ id: i ? undefined : 'waiting', text: part, size: 40, dy: i * 46 - 8 })) };
}

function middleOfStart({ view, connected, nextPuzzle, starting, onPlay }) {
  const action = t('start.play');
  return {
    ...(nextPuzzle ? aboutPuzzle(nextPuzzle, action)
      : { label: action, ...behindResult(view), lines: [{ ...fitted(action, 46, WIDE), dy: 12 }, ...lastResult(view)] }),
    press: onPlay, disabled: !connected || starting,
  };
}

/* The photo of what we made, when there is one, is on every device behind the result. */
const behindResult = view => (view?.result
  ? { tone: 'picture', cover: { href: resultOf(view), tone: 'blue', lines: [] } } : { tone: 'blue', cover: undefined });

/* `recent`: the last game ended today, so what we made is probably still on the table. */
function cornersBefore({ view, recent, photographed, connected, nextPuzzle, assigned, starting, onRole, onReturn, onWhich, onUnassign, onProbe, onShelf, onResult }, watching) {
  const screen = [
    corner('role', 'topLeft', t('role.change'), onRole, 'back'),
    ...orWarning(corner('shelf', 'topRight', t('shelf.open'), onShelf), { connected }),
    recent && view?.count ? corner('result', 'bottomLeft', wayToResult(photographed), onResult)
      : corner('probe', 'bottomLeft', t('app.probe'), onProbe),
  ];
  const last = (id, text, press) => screen.push({ ...corner(id, 'bottomRight', text, press), disabled: !connected || starting });
  if (watching) return screen;
  if (view?.status === 'idle') last('return', t('start.return'), onReturn);
  else if (view?.status !== 'finished' || !view.count) return screen;
  // Only about the game that has just ended.
  else if (assigned === view.game && view.puzzle) last('unassign', t('remote.undo'), onUnassign);
  else if (!view.puzzle && !nextPuzzle) last('which', t('game.which'), onWhich);
  return screen;
}

function cornersOfGame(state, counts, watching) {
  const screen = warnings(state);
  if (counts) {
    screen.push(
      corner('pause', 'topLeft', t('remote.pause'), state.onPause, 'back'), // one step out of the game
      // Under the thumb. It takes back only what this device has added.
      { ...corner('undo', 'bottomRight', t('remote.undo'), state.onUndo), disabled: !state.view.mine },
    );
  } else screen.push(corner('role', 'topLeft', t('role.change'), state.onRole, 'back'));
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
  if (note) lines.push({ ...note, ...fitted(note.text, 17, WIDE, 14), dy: 84 });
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
