/* The game as this device sees it: the last state from the brain plus its own
   actions that the brain has not confirmed yet. */
import { device, load, newId, save } from '/store.js';
import { Link } from '/link.js';

const LATE = 2000; // after this time a confirmation comes without a sound

/* Applies pending actions to a state and moves the timers to `now`. Mirrors app/game.py. */
export function predict(state, receivedAt, pending, now) {
  if (!state) return null;
  const view = { ...state };
  const earlier = [];
  let clock = receivedAt;
  const advance = moment => {
    if (moment <= clock) return;
    if (view.status === 'open' && !view.paused) {
      view.piece_ms += moment - clock;
      view.total_ms += moment - clock;
    }
    clock = moment;
  };
  for (const action of pending) {
    if (action.game !== view.game || view.status === 'finished') continue;
    advance(action.at);
    if (action.type === 'click') {
      earlier.push(view.piece_ms);
      view.piece_ms = 0;
      view.count += 1;
      view.mine += 1;
      if (view.status === 'idle' && !view.paused) view.status = 'open';
    } else if (action.type === 'undo' && view.mine > 0) {
      view.piece_ms += earlier.pop() ?? 0;
      view.count -= 1;
      view.mine -= 1;
    } else if (action.type === 'pause' && view.status === 'open') {
      view.paused = true;
    } else if (action.type === 'resume') {
      view.paused = false;
      view.status = 'open';
    } else if (action.type === 'finish') {
      view.status = 'finished';
      view.ended_at = action.at;
    }
  }
  advance(now);
  return view;
}

export class Table extends EventTarget {
  #state = null;
  #receivedAt = 0;
  #pieces = null;
  #pending = load('pending', []);

  /* `describe()` returns what the brain should know about this device: { roles, camera_failed }. */
  constructor(describe) {
    super();
    this.described = '';
    this.ready = false; // true after the first welcome
    this.cameras = 0; // working ones, also before the game
    this.lowSpace = false; // the photos of a game may not fit on the disk
    this.nextPuzzle = null; // chosen on the shelf for the next game: { id, name, size }
    this.sound = load('sound', null);
    this.link = new Link({
      hello: () => ({
        device,
        ...this.#remember(describe()),
        sound: this.sound,
        pending: this.#pending.map(action => action.id),
      }),
      onMessage: message => this.#receive(message),
      onStatus: () => this.#changed(),
    });
    /* Tells the brain when the role or the camera of this device has changed. */
    this.introduce = () => {
      if (this.connected && this.described !== JSON.stringify(describe())) this.link.introduce();
    };
  }

  #remember(description) {
    this.described = JSON.stringify(description);
    return description;
  }

  get connected() { return this.link.connected; }

  view() { return predict(this.#state, this.#receivedAt, this.#pending, this.link.now()); }

  /* All the pieces ever placed on this server, with those that wait for a confirmation. Before the
     brain answers, it is the number from the last visit. */
  pieces() {
    if (this.#pieces === null) return load('pieces', 0);
    return this.#pieces + (this.view()?.count ?? 0) - (this.#state?.count ?? 0);
  }

  start() {
    this.link.send({ type: 'start', id: newId(), utc_offset: -new Date().getTimezoneOffset() });
  }

  act(type) {
    const view = this.view();
    if (!view || view.status === 'finished') return;
    const action = { type, id: newId(), game: view.game, at: this.link.now() };
    this.#keep([...this.#pending, action]);
    this.link.send(action);
    this.#changed();
  }

  #receive(message) {
    if (message.type === 'welcome') {
      this.sound = message.sound;
      save('sound', message.sound);
      this.#keep(this.#pending.filter(action => !message.known.includes(action.id)));
      this.#accept(message);
      this.ready = true;
      for (const action of this.#pending) this.link.send(action);
      queueMicrotask(this.introduce); // something may have changed while the answer was on its way
    } else if (message.type === 'ack') {
      const action = this.#pending.find(({ id }) => id === message.id);
      this.#keep(this.#pending.filter(({ id }) => id !== message.id));
      this.#accept(message);
      if (action && message.outcome === 'done' && this.link.now() - action.at < LATE) {
        this.dispatchEvent(new CustomEvent('confirmed', { detail: action.type }));
      }
    } else if (message.type === 'state') {
      this.#accept(message);
    } else if (message.type === 'take_photo') {
      this.dispatchEvent(new CustomEvent('photo', { detail: message }));
    }
    if (message.type !== 'pong') this.#changed();
  }

  #accept({ state, cameras = 0, next_puzzle: nextPuzzle = null, pieces = 0, low_space: lowSpace = false }) {
    this.#state = state;
    this.#pieces = pieces;
    this.cameras = cameras;
    this.nextPuzzle = nextPuzzle;
    this.lowSpace = lowSpace;
    this.#receivedAt = this.link.now();
  }

  #keep(pending) {
    this.#pending = pending;
    save('pending', pending);
  }

  #changed() { this.dispatchEvent(new Event('change')); }
}
