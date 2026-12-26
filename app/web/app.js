import { lookUp, pictureFrom } from '/barcode.js';
import { Board } from '/board.js';
import { Camera } from '/camera.js';
import { Gallery } from '/gallery.js';
import { pieces, t, translatePage } from '/i18n.js';
import { loadInvitation } from '/invitation.js';
import { ALL, findMarkers, markersOn } from '/markers.js';
import { Outbox } from '/outbox.js';
import { Reader } from '/reader.js';
import * as screens from '/screens.js';
import { Shelf } from '/shelf.js';
import { play, unlock } from '/sound.js';
import { device, load, newId, save } from '/store.js';
import { setText } from '/svg.js';
import { screenChanged } from '/taps.js';
import { Table } from '/table.js';

const $ = id => document.getElementById(id);
const SURE_TIME = 4000;
const READING_TIME = 10000; // when there is something to read before the second tap
const SETTLING = 400;
const LOOK_FOR_MARKERS = 2000;
const ROLE_LASTS = 6 * 3600 * 1000;
const TAKING = ['photo', 'shot']; // pages with the camera

translatePage();

// { game, name, counts, at }, counts: a camera that also counts pieces. The role is chosen before
// the game: `game` is null until it starts, and again after it ends.
let role = load('role', null);
let starting = false; // this device pressed "Zaczynamy"
let greeted = false;
let sure = 0; // timer: a button that cannot be undone was pressed once and asks again
let quietUntil = 0;
let invitation = {}; // address for guests and its QR code
let codeScreen = ''; // the screen for which it was loaded last
let shown = '';
let meaning = ''; // what the buttons do now, see taps.js
// A page of the shelf over the other screens, or null: { name, id, choosing }. `name` is 'shelf',
// 'card', 'details', 'photo', 'found' or 'size', or about what we made in `game`: 'shot' takes a
// photo of it and 'result' shows it. `choosing` is the ended game that gets the chosen puzzle.
// `up` and `base` are places in the history: of the screen
// above, and of the one from which the shelf was opened.
let page = null;
let assigned = null; // the game that got its puzzle here a moment ago, so it can be taken back
// The barcode seen while a puzzle is being added: { adding, code, state }. `state` is 'asking',
// 'unknown', 'failed' or 'told', when the answer has already been on the screen.
let scanned = null;
// { game, url, before }: the photo of what we made, taken here. It is on the screen until the brain has
// a newer one than `before`.
let fresh = null;
// How many markers this camera sees, or null for someone who does not use them: then nothing is said.
let markers = null;
let scrolled = 0; // how far the collection was scrolled
let mode = 'time'; // what the display on a phone shows: 'time', 'stats' or 'code'

const camera = new Camera($('preview'));
const outbox = new Outbox(() => render());
// A camera also counts pieces, with the space bar, so that a laptop alone is enough to play.
const table = new Table(() => {
  const roles = { remote: ['remote'], camera: ['remote'], display: ['display'] }[role?.name] ?? [];
  // A camera that takes a photo of a box does not look at the table.
  const watches = role?.name === 'camera' && !TAKING.includes(page?.name);
  return {
    roles: camera.working && watches ? [...roles, 'camera'] : roles,
    // Also just after a reload, before the camera starts.
    camera_failed: role?.name === 'camera' && !(camera.working && watches),
  };
});
const board = new Board($('jigsaw'));
const reader = new Reader($('preview'), recognise);
const gallery = new Gallery($('gallery'));
const shelf = new Shelf();
const computer = matchMedia('(hover: hover) and (pointer: fine)');

function act(type) {
  unlock();
  table.act(type);
  const view = table.view();
  if (!view) return;
  const said = {
    click: pieces(view.count),
    undo: t('say.undone', { count: pieces(view.count) }),
    pause: t('say.paused'),
    resume: t('say.resumed'),
  }[type];
  if (said) setText($('say'), said);
}

/* The big piece and the space bar. In a pause they only resume the game. */
function pressPiece() {
  // The second tap of a double tap on "Zaczynamy" or "Układam" is not a placed piece.
  if (performance.now() < quietUntil) return;
  act(table.view()?.paused ? 'resume' : 'click');
}

function togglePause() { act(table.view()?.paused ? 'resume' : 'pause'); }

/* What cannot be undone turns the button red and asks once more. */
function askFirst(action, time) {
  if (sure) { forgetQuestion(); action(); return; }
  sure = setTimeout(() => { forgetQuestion(); render(); }, time);
  render();
}

function forgetQuestion() { clearTimeout(sure); sure = 0; }

function setRole(name) {
  const view = table.view();
  role = name ? { game: view?.status === 'open' ? view.game : null, name, at: Date.now() } : null;
  save('role', role);
  render();
  table.introduce();
}

/* Every screen is an entry in the history, so the "back" gesture and "Wróć" do the same thing. An
   app opened from the home screen icon has no gesture, so every screen needs its own way back. */
const depth = () => history.state?.depth ?? 0;

function enter(state) { history.pushState({ ...state, depth: depth() + 1 }, ''); }

/* Back to the entry `to`. When it is not in the history, because the app was opened further on
   (then `to` may be -1), `state` takes the place of this one. */
function goUp(to, state) {
  const steps = depth() - to;
  if (steps > 0 && to >= 0) history.go(-steps);
  else {
    history.replaceState({ ...state, depth: 0 }, '');
    arrive();
  }
}

/* A photo does not survive a reload, so it has to be taken again. */
const NEEDS_DRAFT = ['found', 'size'];
const withoutPhoto = asked => ({ ...asked, name: 'photo', up: asked.collection });

/* Shows what the current entry says. */
function arrive() {
  if (page?.name === 'shelf') scrolled = scrollY;
  page = history.state?.page ?? null;
  // The puzzle is already on the shelf: its photo is not taken again.
  if (page?.adding && added.has(page.adding)) { history.back(); return; }
  if (NEEDS_DRAFT.includes(page?.name) && !shelf.draft) page = withoutPhoto(page);
  if (page && !NEEDS_DRAFT.includes(page.name)) shelf.load();
  const name = history.state?.role ?? null;
  if (name !== (role?.name ?? null)) setRole(name);
  render();
  table.introduce();
  if (page?.name === 'shelf') scrollTo(0, scrolled);
}

function choose(name) {
  unlock();
  quietUntil = performance.now() + SETTLING;
  setRole(name);
  enter({ role: name });
}

const leaveRole = () => goUp(depth() - 1, {});

function openPage(next) {
  const up = depth();
  enter({ role: role?.name, page: { base: up, ...page, up, ...next } });
  arrive();
}

/* The screen above, for an app opened directly on this one. */
const ABOVE = { shelf: null, card: 'shelf', details: 'card', photo: 'shelf', found: 'photo', size: 'photo', shot: null, result: null };

function leavePage() {
  const above = ABOVE[page.name];
  goUp(page.up ?? 0, { role: role?.name, page: above && { ...page, name: above } });
}

/* From any page of the shelf to the screen from which it was opened. */
const leaveShelf = () => goUp(page.base ?? 0, { role: role?.name });

const added = new Set(); // photos of boxes that already became puzzles

/* From the collection: either the card of the puzzle, or the answer to "Które to puzzle?". */
async function choosePuzzle(id) {
  if (!page.choosing) openPage({ name: 'card', id });
  else if (await answerWhich(id)) leaveShelf();
}

async function answerWhich(id) {
  const { choosing } = page;
  const worked = await shelf.assign(choosing, id);
  if (worked) assigned = choosing;
  return worked;
}

/* "Wybierz do gry". When a game is on, it gets this puzzle, otherwise the next one. */
async function playPuzzle(id) {
  const view = table.view();
  if (await (view?.status === 'open' ? shelf.assign(view.game, id) : shelf.choose(id))) leaveShelf();
}

async function photographBox() {
  unlock();
  const taken = await camera.take(() => table.link.now());
  if (taken && page?.name === 'photo') askForSize(taken.blob);
}

/* The game that the page is about: the last one, or one from the history of a puzzle. */
function gameHere() {
  const view = table.view();
  const puzzle = shelf.find(page.id);
  if (view?.game === page.game) return { made: view, puzzle: view.puzzle };
  return { made: puzzle?.games.find(({ game }) => game === page.game), puzzle };
}

/* The photo of what we made: the one that is there, otherwise the camera. */
function openResult(game) {
  openPage({ name: game.result || fresh?.game === game.game ? 'result' : 'shot', game: game.game });
}

/* It goes the same way as photos of the table, so it also waits for a lost connection. */
async function photographResult() {
  unlock();
  const taken = await camera.take(() => table.link.now());
  if (!taken || page?.name !== 'shot') return;
  if (fresh) URL.revokeObjectURL(fresh.url);
  fresh = { game: page.game, url: URL.createObjectURL(taken.blob), before: gameHere().made?.result };
  outbox.add({ id: newId(), device, game: page.game, reason: 'result', ...taken });
  quietUntil = performance.now() + SETTLING;
  if (page.again) { history.back(); return; } // to the photo that it replaces
  history.replaceState({ ...history.state, page: { ...page, name: 'result' } }, '');
  arrive();
}

function takeResultAgain() {
  if (performance.now() < quietUntil) return;
  openPage({ name: 'shot', again: true });
}

function askForSize(blob) {
  shelf.begin(blob, { ean: codeHere()?.code });
  openPage({ name: 'size' });
}

/* The barcode belongs to the puzzle that is being added, also when nobody knows it. */
const codeHere = () => (scanned?.adding === page?.adding ? scanned : null);

/* A barcode in front of the camera: first our own shelf, then the public database. When both are
   of no use, the photo is taken as usual and the code is kept, so the shelf knows it next time. */
async function recognise(code) {
  if (page?.name !== 'photo' || codeHere()?.code === code) return;
  const mine = { adding: page.adding, code, state: 'asking' };
  scanned = mine;
  // Somebody may take a photo, leave or show another box in the meantime.
  const waiting = () => scanned === mine && page?.name === 'photo' && page.adding === mine.adding;
  render();
  if (!shelf.puzzles) await shelf.load();
  const known = shelf.puzzles?.find(puzzle => puzzle.ean === code);
  if (known && waiting()) { mine.state = 'told'; openKnown(known.id); return; }
  let puzzle = null;
  let blob = null;
  try {
    puzzle = await lookUp(code);
    if (puzzle && waiting()) blob = await pictureFrom(puzzle.pictures);
    mine.state = puzzle ? 'told' : 'unknown';
  } catch { mine.state = 'failed'; }
  if (puzzle && waiting()) {
    shelf.begin(blob, { ...puzzle, ean: code });
    quietUntil = performance.now() + SETTLING; // the screen changes by itself, maybe under a finger
    openPage({ name: puzzle.size ? 'found' : 'size' });
  } else render();
}

/* Already on the shelf: the same as choosing it there. */
async function openKnown(id) {
  if (page.choosing) { await choosePuzzle(id); return; }
  showCard(id);
}

/* The card takes the place of the photo or the question, and leads back to the collection. */
function showCard(id) {
  history.replaceState({ role: role?.name, depth: depth(), page: { name: 'card', id, base: page.base, up: page.collection } }, '');
  arrive();
}

/* `count` is null when it is not one of the usual numbers: then the form asks for it, as also when
   something has to be `corrected`. */
async function addPuzzle(count, corrected = count === null) {
  if (performance.now() < quietUntil) return;
  const { choosing } = page;
  const { id } = shelf.draft;
  if (!await shelf.add(count)) return;
  if (choosing && !await answerWhich(id)) return;
  shelf.forget();
  added.add(page.adding);
  if (choosing) { leaveShelf(); return; }
  showCard(id);
  if (corrected) editPuzzle(id);
}

function editPuzzle(id) { location.href = `/puzzle.html?id=${id}`; }

function startGame() {
  unlock();
  starting = true;
  table.start();
  render();
  setTimeout(() => { starting = false; render(); }, 5000);
}

/* `ready` is a device with a role that waits for the start. */
function viewName(view) {
  if (!table.ready) return 'connecting';
  if (page) return page.name;
  if (!role) return 'join';
  if (role.game && role.game === view?.game) return role.name;
  return view?.status === 'open' ? 'join' : 'ready';
}

/* Someone who opens the app the next day chooses again, and decides whether to go back to a game
   that waits. */
function isOld(view) {
  if (role.game) return role.game !== view?.game || view.status !== 'open';
  return !(Date.now() - role.at < ROLE_LASTS);
}

/* The role goes with the game: devices that wait enter it together when somebody starts it, and
   after the end they wait for the next one in the same roles. */
function followGame(view) {
  const open = view?.status === 'open';
  if (open) starting = false;
  if (!role) return;
  if (open && !role.game) {
    role.game = view.game;
    quietUntil = performance.now() + SETTLING;
    if (page) { leaveShelf(); page = null; }
  } else if (role.game && (!view || (role.game === view.game && view.status === 'finished'))) {
    Object.assign(role, { game: null, at: Date.now() });
  } else return;
  save('role', role);
}

function piecesOfShelf(name, view) {
  const puzzle = shelf.find(page.id);
  const { choosing } = page;
  const common = {
    view, puzzle, nextPuzzle: table.nextPuzzle, puzzles: shelf.puzzles, draft: shelf.draft, failed: shelf.failed, busy: shelf.busy, camera, sure: Boolean(sure),
    connected: table.connected && !shelf.failed,
    onBack: leavePage,
    onAdd: () => openPage({ name: 'photo', adding: newId(), collection: depth() }),
    onPuzzle: choosePuzzle,
    onDetails: () => openPage({ name: 'details' }),
    onEdit: () => editPuzzle(page.id),
    onReset: () => askFirst(() => shelf.reset(page.id), READING_TIME),
    onPlay: () => playPuzzle(page.id),
    onUnchoose: () => shelf.choose(null),
    onTake: photographBox,
    onSkip: () => askForSize(null),
    onRetry: () => camera.open(),
    onSize: count => addPuzzle(count),
    onAccept: () => addPuzzle(shelf.draft.size),
    onCorrect: () => addPuzzle(shelf.draft.size, true),
    code: codeHere(),
    onAgain: takeResultAgain,
    onResult: () => openResult(puzzle.games.find(game => game.result) ?? puzzle.games[0]),
  };
  if (name === 'shot') return screens.shot({ ...common, onTake: photographResult });
  if (name === 'result') {
    const here = gameHere();
    const newest = fresh?.game === page.game && fresh.before === here.made?.result;
    return screens.result({ ...common, ...here, fresh: newest ? fresh.url : null });
  }
  // Just after opening, or when somebody else has removed it.
  if ((name === 'card' || name === 'details') && !puzzle) return screens.shelf({ ...common, puzzles: null });
  return screens[name](common);
}

function piecesFor(name, view) {
  if (page && name === page.name) return piecesOfShelf(name, view);
  const common = {
    view, invitation, mode, starting, assigned, cameras: table.cameras, nextPuzzle: table.nextPuzzle, before: name === 'ready', camera, keys: computer.matches && !load('space', false),
    counts: Boolean(role?.counts), sure: Boolean(sure), connected: table.connected, waiting: outbox.size,
    lowSpace: table.lowSpace, markers: role?.name === 'camera' && camera.working && markers !== null ? { seen: markers, all: ALL } : null,
    onPlay: startGame,
    onReturn: () => act('resume'),
    onProbe: () => { location.href = '/probe.html'; },
    onShelf: () => openPage({ name: 'shelf' }),
    onWhich: () => openPage({ name: 'shelf', choosing: view.game }),
    onUnassign: () => shelf.assign(view.game, null),
    recent: view?.ended_at && table.link.now() - view.ended_at < ROLE_LASTS,
    photographed: Boolean(view?.result) || (fresh && fresh.game === view?.game),
    onResult: () => openResult(view),
    onPiece: pressPiece,
    onUndo: () => act('undo'),
    onPause: togglePause,
    onFinish: () => askFirst(() => act('finish'), SURE_TIME),
    onRetry: () => camera.open(),
    onAddress: () => { location.href = `/address.html${view.paused ? '?paused' : ''}`; },
    onMode: next => { mode = next; render(); },
  };
  if (name === 'connecting') return screens.connecting();
  if (name === 'join') return screens.choice({ ...common, onRole: choose });
  return screens[role.name]({ ...common, onRole: leaveRole });
}

function render() {
  const view = table.view();
  if (table.ready && !greeted) {
    greeted = true;
    if (role && isOld(view)) role = null;
    restorePage();
    if (!role && history.state?.role) history.replaceState({ page, depth: depth() }, '');
    // After a reload the entry is already in the history.
    if (role && !history.state?.role && !page) enter({ role: role.name });
  }
  if (table.ready) followGame(view);

  const name = viewName(view);
  const back = Boolean(view?.paused) && ['remote', 'display', 'camera'].includes(name);
  camera.want(TAKING.includes(name) || (role?.name === 'camera' && ['ready', 'camera'].includes(name)));
  reader.want(name === 'photo' && camera.working);
  document.body.dataset.camera = camera.working ? 'live' : '';
  const screen = `${name} ${role?.name} ${back}`;
  if (screen !== shown) {
    shown = screen;
    forgetQuestion();
    if (name !== 'display' || back) mode = 'time';
    document.body.dataset.view = name;
    document.body.dataset.surface = back ? 'back' : 'front';
    // The bar at the top of the phone gets the colour of the screen.
    document.querySelector('meta[name=theme-color]').content = getComputedStyle(document.body).backgroundColor;
  }
  if (meaning !== `${screen} ${page?.id} ${Boolean(sure)}`) {
    meaning = `${screen} ${page?.id} ${Boolean(sure)}`;
    screenChanged();
  }
  // Loaded in advance, so that it is ready when a pause comes, and again in every pause.
  const wantsCode = ['remote', 'display', 'camera'].includes(name) ? screen : '';
  if (wantsCode !== codeScreen) {
    codeScreen = wantsCode;
    if (wantsCode) loadInvitation().then(loaded => { invitation = loaded; render(); }, () => { codeScreen = ''; });
  }
  const pieces = piecesFor(name, view);
  const collection = pieces.some(piece => piece.place === 'item');
  document.body.toggleAttribute('data-empty', name === 'shelf' && !collection);
  const placed = table.pieces();
  if (table.ready && placed !== load('pieces', null)) save('pieces', placed); // for the pages of their own
  if (collection) gallery.show(pieces, placed);
  else board.show({ placed, back, pieces });
}

/* After a reload, or on the way back from a page of its own. */
function restorePage() {
  const id = new URLSearchParams(location.search).get('puzzle');
  const opened = id ? { name: 'card', id, base: -1 } : location.search === '?shelf' ? { name: 'shelf', base: -1 } : null;
  if (opened) history.replaceState({ role: role?.name, page: opened, depth: 0 }, '', '/');
  page = history.state?.page ?? null;
  if (NEEDS_DRAFT.includes(page?.name)) page = withoutPhoto(page);
  if (page) shelf.load();
}

camera.addEventListener('change', () => queueMicrotask(() => { render(); table.introduce(); }));
table.addEventListener('photo', async ({ detail: { game, number, reason } }) => {
  const photo = await camera.take(() => table.link.now());
  if (!photo) return;
  const found = await markersOn(photo.blob);
  countMarkers(found);
  outbox.add({ id: newId(), device, game, number, reason, ...photo, markers: found });
});

function countMarkers(found) {
  if (!found) return;
  if (found.length) save('markers', true);
  markers = found.length || load('markers', false) ? found.length : null;
  render();
}

/* Before the game there is time to aim the camera, so it says at once how many it sees. */
let looking = false;
setInterval(async () => {
  const { picture } = camera;
  if (looking || document.hidden || role?.name !== 'camera' || document.body.dataset.view !== 'ready' || !picture) return;
  looking = true;
  countMarkers(await findMarkers(picture.source, picture.width, picture.height));
  looking = false;
}, LOOK_FOR_MARKERS);

addEventListener('popstate', () => { if (table.ready) arrive(); });
// A page kept by the browser may show old things.
addEventListener('pageshow', event => { if (event.persisted) location.reload(); });

shelf.addEventListener('change', () => {
  // Somebody has removed the puzzle that is on the screen.
  if (page?.id && shelf.puzzles && !shelf.failed && !shelf.find(page.id)) {
    history.replaceState({ role: role?.name, depth: depth(), page: { name: 'shelf', up: page.collection ?? 0, base: page.base } }, '');
    page = history.state.page;
  }
  render();
});

/* On a computer the space bar counts a piece and Backspace undoes it, wherever the focus is. */
addEventListener('keydown', event => {
  if (![' ', 'Backspace'].includes(event.key) || !['remote', 'camera'].includes(document.body.dataset.view)) return;
  event.preventDefault();
  document.activeElement?.blur();
  if (event.repeat) return;
  if (event.key === ' ') {
    save('space', true);
    if (role.name === 'camera' && !role.counts) { role.counts = true; save('role', role); }
    pressPiece();
  } else if (!table.view()?.paused) act('undo');
});

table.addEventListener('change', render);
table.addEventListener('confirmed', event => play(table.sound, event.detail));
setInterval(render, 250);
render();

/* The screen stays on during a game. The system releases the lock when the page is hidden. */
let lock = null;
async function stayAwake() {
  const wanted = !document.hidden && ['ready', 'remote', 'display', 'camera'].includes(document.body.dataset.view);
  if (!wanted || (lock && !lock.released) || !navigator.wakeLock) return;
  try { lock = await navigator.wakeLock.request('screen'); } catch { /* battery saver may refuse */ }
}
document.addEventListener('visibilitychange', stayAwake);
document.addEventListener('click', () => setTimeout(stayAwake, 300));
