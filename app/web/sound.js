/* Device sounds, as in docs/remote-model.html. */
const SOUNDS = [
  { name: 'Drewno', wave: 'triangle', f: 820, d: .07, partials: [[1, 1], [2.7, .35]] },
  { name: 'Dzwonek', wave: 'sine', f: 1319, d: .55, partials: [[1, .7], [2.76, .25], [5.4, .1]] },
  { name: 'Kropla', wave: 'sine', f: 480, to: 2.4, d: .11, partials: [[1, 1]] },
  { name: 'Marimba', wave: 'sine', f: 392, d: .3, partials: [[1, 1], [3.9, .3]] },
  { name: 'Struna', wave: 'sawtooth', f: 196, d: .34, partials: [[1, .45], [2.01, .2]] },
  { name: 'Ptaszek', wave: 'sine', f: 2100, to: 1.35, d: .07, partials: [[1, .55]], twice: .09 },
];
const PATTERNS = { click: [1], undo: [1, .67], pause: [1, 1], resume: [.75, 1] };
// From the seventh device on, the same sounds at another pitch.
const PITCHES = [1, 1.335, .75, 1.5];

let audio = null;

/* Must run inside a tap or key press: phones refuse to start audio at any other time. */
export function unlock() {
  try {
    audio ??= new AudioContext();
    if (audio.state !== 'running') audio.resume();
  } catch { /* no sound on this device */ }
}

function note(sound, pitch, delay) {
  for (const repeat of sound.twice ? [0, sound.twice] : [0]) {
    for (const [multiple, loudness] of sound.partials) {
      const oscillator = audio.createOscillator();
      const gain = audio.createGain();
      const t = audio.currentTime + .01 + delay + repeat;
      const d = sound.d / (multiple > 1 ? 1.6 : 1);
      const frequency = sound.f * multiple * pitch;
      oscillator.type = sound.wave;
      oscillator.frequency.setValueAtTime(frequency, t);
      if (sound.to) oscillator.frequency.exponentialRampToValueAtTime(frequency * sound.to, t + sound.d);
      gain.gain.setValueAtTime(.0001, t);
      gain.gain.exponentialRampToValueAtTime(.35 * loudness, t + .006);
      gain.gain.exponentialRampToValueAtTime(.0001, t + .006 + d);
      oscillator.connect(gain).connect(audio.destination);
      oscillator.start(t);
      oscillator.stop(t + d + .05);
    }
  }
}

export function play(number, action) {
  if (!audio || !(action in PATTERNS)) return;
  const pitch = PITCHES[Math.floor(number / SOUNDS.length) % PITCHES.length];
  PATTERNS[action].forEach((step, i) => note(SOUNDS[number % SOUNDS.length], step * pitch, i * .17));
}
