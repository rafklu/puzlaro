# Step 1: a game on any set of devices

**Goal:** play a real game and end up with a complete set of photos and clicks on disk.

**In scope:** a container image with automatic HTTPS, starting a game from a phone, remotes, cameras, a display with a QR code, device sounds, saving photos and events.

**Out of scope:** voice mode, the shelf and barcodes, image analysis, a live map. Design the communication so that voice can later be just another source of clicks.

The Polish interface labels quoted here are translated in `docs/SPEC.md`.

## Stages

After each stage: tests pass, commit, a list of things to check on a phone, and stop.

### A. Connectivity probe

The biggest risk, so it comes first. A minimal page with no game and no visual design.

- The container reads its address from the first HTTP visit, creates its own CA and certificate, and redirects to HTTPS.
- The page shows the results of four probes: WebSocket, SSE with POST, camera, sound after a tap.
- The user checks it on an iPhone and on Android, in the browser and from the home screen icon.

**Outcome:** a decision whether the fallback channel is enough on an iPhone or the certificate has to be installed. Add it to `docs/SPEC.md`.

### B. Game engine

`app/game.py` and event storage, without an interface.

- Clicks, undo from a given device, pause, automatic closing and resuming.
- Restoring state from `events.jsonl`, resilience to repeated and late events.
- A test based on the first game: 194 pieces in 38 minutes, intervals from 0.4 s.

### C. Remote and display

- The remote screen follows the "Look" section of `docs/SPEC.md`, with the same shape on all remotes.
- Assigning sounds and playing them after an `ack`.
- "Trwa gra": "Układam", "Jestem kamerą", "Tylko patrzę".
- Working offline and sending pending clicks later.

### D. Camera

- A photo 1.5 s after a click, shared by all clicks within that window, and every 20 s when idle.
- The highest resolution the browser provides. Record it in the event.
- A photo queue on the device and upload retries.

### E. Release

- An image for `amd64` and `arm64`, `compose.yml`, and a README checked on a clean computer.

## Acceptance criteria

1. A phone opens the address, accepts the certificate once and starts a game with two buttons, the role and "Zaczynamy", on Android and on an iPhone.
2. The game works on a single phone, without a camera and without a laptop.
3. The game works with only a camera: photos are taken every 20 s.
4. A second phone opens the same address, sees the game in progress and joins as a camera.
5. A laptop is a camera, a display and a space bar remote at the same time.
6. Two remotes click at the same time and the count is correct.
7. After a click the shape changes on all remotes, and only the one that was pressed plays a sound.
8. Two devices have different sounds.
9. After a click the photo file appears in the game folder within 5 s.
10. "Cofnij" on one phone does not remove a click from another, and it restores the previous shape.
11. "Pauza" stops the timer and the photos on all devices.
12. A remote loses the network, receives 3 clicks and reconnects: the count goes up by exactly 3.
13. After the camera page is closed, the remote shows "Brak kamery" within 15 s.
14. Restarting the container during a game does not lose state.
15. A person who does not know the project starts a game within 5 minutes by following the README, without editing any files.
16. The same image works on `amd64` and `arm64`.

For automated tests: Chromium with a fake camera (`--use-fake-device-for-media-stream`, `--use-fake-ui-for-media-stream`).
