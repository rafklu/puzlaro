import { duration, pieces, t, translatePage } from '/i18n.js';
import { Invitation, loadInvitation } from '/invitation.js';
import { Remote, setText } from '/remote.js';
import { play, unlock } from '/sound.js';
import { load, save } from '/store.js';
import { Table } from '/table.js';

const $ = id => document.getElementById(id);
const all = selector => document.querySelectorAll(selector);

translatePage();
setText($('connecting'), t('app.connecting'));

// The role belongs to one game: in the next one the device is asked again.
let role = load('role', null); // { game, name }
let starting = false; // this device pressed "Układamy" and becomes a remote
let greeted = false;

// The display also counts pieces, with the space bar.
const rolesNow = () => ({ remote: ['remote'], camera: ['camera'], display: ['display', 'remote'] })[role?.name] ?? [];
const table = new Table(rolesNow);
const remote = new Remote({
  // The QR code is only for scanning: a tap on it must not start the game.
  big: () => { if (!remote.showsCode) pressPiece(); },
  undo: () => act('undo'),
  pause: togglePause,
  role: leaveRole,
  finish: confirmed($('finish'), text => remote.label('finish', text)),
});
let codeScreen = ''; // the screen for which the QR code was loaded last
const displayInvitation = new Invitation(document.querySelector('[data-for=display] [data-invitation]'));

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
function pressPiece() { act(table.view()?.paused ? 'resume' : 'click'); }
function togglePause() { act(table.view()?.paused ? 'resume' : 'pause'); }

/* Ending cannot be undone, so the button turns red and asks once more.
   Returns what to do on a press. */
function confirmed(button, setLabel) {
  let timer = 0;
  const reset = () => { clearTimeout(timer); timer = 0; button.classList.remove('sure'); setLabel(t('game.finish')); };
  queueMicrotask(reset);
  return () => {
    if (timer) { reset(); act('finish'); return; }
    button.classList.add('sure');
    setLabel(t('game.finishSure'));
    timer = setTimeout(reset, 4000);
  };
}

function setRole(name) {
  role = name ? { game: table.view().game, name } : null;
  save('role', role);
  table.link.introduce();
  render();
}

function choose(name) {
  unlock();
  setRole(name);
  // The system "back" gesture leads from a role to the choice of roles.
  history.pushState({ role: name }, '');
}

/* An app opened from the home screen icon has no "back", so every role has a button for this. */
function leaveRole() {
  history.replaceState(null, '');
  setRole(null);
}

function viewName(view) {
  if (!table.ready) return 'connecting';
  if (!view || view.status === 'finished') return 'start';
  if (role?.game === view.game) return role.name;
  return view.status === 'idle' ? 'start' : 'join';
}

function render() {
  const view = table.view();
  if (table.ready && !greeted) {
    greeted = true;
    // Someone who opens the app the next day decides whether to go back to that game.
    if (view?.status === 'idle') role = null;
    // After a reload the entry is already in the history.
    if (role && role.game === view?.game && !history.state?.role) history.pushState({ role: role.name }, '');
  }
  if (starting && view?.status === 'open') {
    starting = false;
    choose('remote');
    return;
  }

  const name = viewName(view);
  document.body.dataset.view = name;
  for (const section of all('[data-for]')) section.hidden = section.dataset.for !== name;
  $('offline').hidden = table.connected || name === 'connecting' || name === 'remote';
  for (const button of [$('play'), $('return')]) button.disabled = !table.connected || starting;

  if (name === 'connecting') setText($('connecting'), t('app.connecting'));
  if (view) for (const element of all('[data-count]')) setText(element, pieces(view.count));

  if (name === 'start') {
    $('return').hidden = view?.status !== 'idle';
    $('last').hidden = !view;
    if (view) setText($('last'), t('start.last', { count: pieces(view.count), time: duration(view.total_ms) }));
  }
  if (name === 'remote') {
    remote.show(view, table.connected);
  }
  if (name === 'display') {
    setText($('display-total'), duration(view.total_ms));
    setText($('display-piece'), duration(view.piece_ms));
    setText($('display-pause'), t(view.paused ? 'remote.resume' : 'remote.pause'));
    $('display-undo').disabled = view.mine === 0;
    $('display-notice').hidden = !view.paused && view.status !== 'idle';
    setText($('display-notice'), t(view.paused ? 'display.paused' : 'display.idle'));
  }
  // Loaded in advance, so that it is ready when the pieces turn, and again in every pause.
  const screen = name === 'remote' ? `${name} ${view.paused}` : '';
  if (screen !== codeScreen) {
    codeScreen = screen;
    if (screen) loadInvitation().then(({ code }) => { remote.setCode(code); render(); }, () => { codeScreen = ''; });
  }
  displayInvitation.show(name === 'display');
}

$('play').addEventListener('click', () => {
  unlock();
  starting = true;
  table.start();
  render();
  setTimeout(() => { starting = false; render(); }, 5000);
});
$('return').addEventListener('click', () => { act('resume'); choose('remote'); });
$('display-undo').addEventListener('click', () => act('undo'));
$('display-pause').addEventListener('click', togglePause);
for (const button of all('button[data-role]')) button.addEventListener('click', () => choose(button.dataset.role));
for (const button of all('[data-change-role]')) button.addEventListener('click', leaveRole);

for (const button of all('[data-finish]')) {
  button.addEventListener('click', confirmed(button, text => setText(button, text)));
}

addEventListener('popstate', event => {
  if (table.ready && table.view()) setRole(event.state?.role ?? null);
});

/* The space bar counts wherever the focus is, so a click on "Cofnij" before it does no harm. */
addEventListener('keydown', event => {
  const counts = ['remote', 'display'].includes(document.body.dataset.view);
  if (event.key !== ' ' || !counts || event.target.matches?.('input')) return;
  event.preventDefault();
  document.activeElement?.blur();
  if (!event.repeat) pressPiece();
});

table.addEventListener('change', render);
table.addEventListener('confirmed', event => play(table.sound, event.detail));
setInterval(render, 250);

/* The screen stays on during a game. The system releases the lock when the page is hidden. */
let lock = null;
async function stayAwake() {
  const wanted = !document.hidden && ['remote', 'display', 'camera'].includes(document.body.dataset.view);
  if (!wanted || (lock && !lock.released) || !navigator.wakeLock) return;
  try { lock = await navigator.wakeLock.request('screen'); } catch { /* battery saver may refuse */ }
}
document.addEventListener('visibilitychange', stayAwake);
document.addEventListener('click', () => setTimeout(stayAwake, 300));
