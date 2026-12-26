import { t, translatePage } from '/i18n.js';

const TIMEOUT = 8000;
const $ = id => document.getElementById(id);
// crypto.randomUUID needs a secure context, and this page may run without one.
const clientId = [...crypto.getRandomValues(new Uint8Array(12))]
  .map(byte => byte.toString(16).padStart(2, '0')).join('');
const standalone = matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
const results = {
  websocket: { status: 'running', detail: '' },
  sse: { status: 'running', detail: '' },
  camera: { status: 'waiting', detail: '' },
  sound: { status: 'waiting', detail: '' },
};

class ProbeError extends Error {}

function render() {
  $('results').replaceChildren(...Object.entries(results).map(([name, { status, detail }]) => {
    const item = document.createElement('li');
    const label = document.createElement('span');
    label.className = 'status';
    label.textContent = t(`status.${status}`);
    item.dataset.probe = name;
    item.dataset.status = status;
    item.append(`${t(`name.${name}`)}: `, label, detail ? ` (${detail})` : '');
    return item;
  }));
}

let reportTimer = 0;
function set(name, status, detail = '') {
  results[name] = { status, detail };
  render();
  clearTimeout(reportTimer);
  reportTimer = setTimeout(() => {
    fetch('/probe/report', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ standalone, results, agent: navigator.userAgent }),
    }).catch(() => {});
  }, 500);
}

async function run(name, probe) {
  set(name, 'running');
  try {
    set(name, 'ok', await probe());
  } catch (error) {
    set(name, 'failed', error instanceof ProbeError ? error.message : `${error.name}: ${error.message}`);
  }
}

/* Runs `start(done, fail)`; it returns a function that cleans up. */
function withTimeout(start) {
  let cleanUp = () => {};
  return new Promise((resolve, reject) => {
    const fail = key => reject(new ProbeError(t(key)));
    setTimeout(() => fail('detail.timeout'), TIMEOUT);
    cleanUp = start(resolve, fail);
  }).finally(() => cleanUp());
}

const probeWebSocket = () => withTimeout((done, fail) => {
  const started = performance.now();
  const scheme = location.protocol === 'https:' ? 'wss' : 'ws';
  const socket = new WebSocket(`${scheme}://${location.host}/probe/ws`);
  socket.onopen = () => socket.send(clientId);
  socket.onmessage = event => {
    if (event.data === clientId) done(`${Math.round(performance.now() - started)} ms`);
  };
  socket.onclose = () => fail('detail.closed');
  return () => socket.close();
});

const probeSse = () => withTimeout((done, fail) => {
  const started = performance.now();
  const source = new EventSource(`/probe/sse/${clientId}`);
  source.onopen = async () => {
    try {
      const response = await fetch(`/probe/send/${clientId}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id: clientId }),
      });
      if (!response.ok) fail('detail.closed');
    } catch {
      fail('detail.closed');
    }
  };
  source.onmessage = event => {
    if (JSON.parse(event.data).id === clientId) done(`${Math.round(performance.now() - started)} ms`);
  };
  source.onerror = () => {
    if (source.readyState === EventSource.CLOSED) fail('detail.closed');
  };
  return () => source.close();
});

async function probeCamera() {
  if (!navigator.mediaDevices?.getUserMedia) throw new ProbeError(t('detail.insecure'));
  const stream = await navigator.mediaDevices.getUserMedia({
    video: { facingMode: 'environment', width: { ideal: 4096 }, height: { ideal: 3072 } },
  });
  const video = $('preview');
  video.srcObject = stream;
  video.hidden = false;
  try {
    await video.play();
    return `${video.videoWidth} x ${video.videoHeight}`;
  } finally {
    setTimeout(() => {
      for (const track of stream.getTracks()) track.stop();
      video.srcObject = null;
      video.hidden = true;
    }, 5000);
  }
}

let audio = null;
function tone(frequency) {
  const oscillator = audio.createOscillator();
  const gain = audio.createGain();
  const now = audio.currentTime + 0.01;
  oscillator.type = 'triangle';
  oscillator.frequency.value = frequency;
  gain.gain.setValueAtTime(0.4, now);
  gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.4);
  oscillator.connect(gain).connect(audio.destination);
  oscillator.start(now);
  oscillator.stop(now + 0.45);
}

/* The second tone plays outside the tap handler, as in the game after `ack`. */
function playSounds() {
  try {
    audio ??= new AudioContext();
    audio.resume();
    tone(660);
    setTimeout(() => { tone(990); $('heard').hidden = false; }, 1500);
    set('sound', 'running');
  } catch (error) {
    set('sound', 'failed', `${error.name}: ${error.message}`);
  }
}

$('localhost').hidden = !['localhost', '127.0.0.1', '[::1]'].includes(location.hostname);
$('mode').textContent = t(standalone ? 'probe.modeStandalone' : 'probe.modeBrowser');
$('agent').textContent = navigator.userAgent;
$('camera').addEventListener('click', () => run('camera', probeCamera));
$('sound').addEventListener('click', playSounds);
$('again').addEventListener('click', () => location.reload());
$('heard').addEventListener('click', event => {
  const heard = event.target.dataset.heard;
  if (heard === undefined) return;
  $('heard').hidden = true;
  set('sound', heard === '2' ? 'ok' : 'failed', t(`detail.sound${heard}`));
});

translatePage();
render();
run('websocket', probeWebSocket);
run('sse', probeSse);
