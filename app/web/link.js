/* Connection with the brain. WebSocket first; SSE with POST when it fails.
   Reconnects by itself and measures the clock difference. */
import { newId } from '/store.js';

const HEARTBEAT = 4000;
const SILENCE = 10000;
const OPENING = 5000;
const DELAYS = [300, 1000, 2000, 3000];

function openWebSocket(onMessage, onClose) {
  const scheme = location.protocol === 'https:' ? 'wss' : 'ws';
  const socket = new WebSocket(`${scheme}://${location.host}/ws`);
  let onOpen = () => {};
  socket.onopen = () => onOpen();
  socket.onmessage = event => onMessage(JSON.parse(event.data));
  socket.onclose = onClose;
  return {
    set onopen(handler) { onOpen = handler; },
    send: message => { if (socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify(message)); },
    close: () => { socket.onclose = null; socket.onmessage = null; socket.close(); },
  };
}

function openStream(onMessage, onClose) {
  const client = newId();
  const source = new EventSource(`/sse/${client}`);
  let onOpen = () => {};
  let queue = Promise.resolve();
  let closed = false;
  const fail = () => { if (!closed) { closed = true; source.close(); onClose(); } };
  source.onopen = () => onOpen();
  source.onmessage = event => onMessage(JSON.parse(event.data));
  // EventSource would retry with the same address; the link starts over instead.
  source.onerror = fail;
  return {
    set onopen(handler) { onOpen = handler; },
    // One request at a time keeps the actions in order.
    send: message => {
      queue = queue.then(async () => {
        if (closed) return;
        const response = await fetch(`/send/${client}`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(message),
        });
        if (!response.ok) throw new Error(response.status);
      }).catch(fail);
    },
    close: () => { closed = true; source.close(); },
  };
}

export class Link {
  /* `hello()` returns the introduction, `onMessage(message)` gets everything from the brain,
     `onStatus(connected)` reports changes. */
  constructor({ hello, onMessage, onStatus }) {
    Object.assign(this, { hello, onMessage, onStatus });
    this.connected = false;
    this.offset = 0; // brain time minus device time
    this.bestTrip = Infinity;
    this.attempt = 0;
    this.channel = null;
    setInterval(() => this.#beat(), HEARTBEAT);
    addEventListener('online', () => this.#restart());
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden && Date.now() - this.heard > SILENCE) this.#restart();
    });
    this.#open();
  }

  now() { return Math.round(Date.now() + this.offset); }

  send(message) { if (this.connected) this.channel.send(message); }

  /* Introduce the device again, e.g. after it changed its role. */
  introduce() { this.channel?.send({ type: 'hello', sent: Date.now(), ...this.hello() }); }

  #open() {
    clearTimeout(this.timer);
    this.heard = Date.now();
    const open = this.attempt % 2 ? openStream : openWebSocket;
    let channel = null;
    const lost = () => { if (this.channel === channel) this.#lost(); };
    try {
      channel = open(message => { if (this.channel === channel) this.#receive(message); }, lost);
    } catch {
      this.channel = null;
      this.#lost();
      return;
    }
    this.channel = channel;
    channel.onopen = () => this.introduce();
    this.timer = setTimeout(lost, OPENING);
  }

  #receive(message) {
    this.heard = Date.now();
    if (message.type === 'welcome' || message.type === 'pong') this.#measure(message);
    if (message.type === 'welcome') {
      clearTimeout(this.timer);
      this.attempt = 0;
      this.connected = true;
    }
    this.onMessage(message);
    if (message.type === 'welcome') this.onStatus(true);
  }

  #measure({ sent, now }) {
    const trip = Date.now() - sent;
    if (!(trip >= 0)) return;
    const offset = now + trip / 2 - Date.now();
    // A fast exchange is the most accurate. A big difference means a clock was changed.
    if (trip <= this.bestTrip || Math.abs(offset - this.offset) > 2000) {
      this.bestTrip = trip;
      this.offset = offset;
    }
  }

  #beat() {
    if (!this.connected) return;
    if (Date.now() - this.heard > SILENCE) this.#lost();
    else this.channel.send({ type: 'heartbeat', sent: Date.now() });
  }

  #lost() {
    clearTimeout(this.timer);
    this.channel?.close();
    this.channel = null;
    const wasConnected = this.connected;
    this.connected = false;
    if (wasConnected) this.onStatus(false);
    this.timer = setTimeout(() => this.#open(), DELAYS[Math.min(this.attempt, DELAYS.length - 1)]);
    this.attempt += 1;
  }

  #restart() {
    if (this.connected && Date.now() - this.heard < SILENCE) return;
    clearTimeout(this.timer);
    this.channel?.close();
    this.channel = null;
    if (this.connected) { this.connected = false; this.onStatus(false); }
    this.#open();
  }
}
