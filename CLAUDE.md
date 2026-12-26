# Puzlaro

A jigsaw puzzle chronicle and an app for solving puzzles as a team. It remembers which puzzles we have and which we have already solved, counts placed pieces, takes photos of the table and shows which areas were the hardest. It runs as a container that anyone can host at home.

## Before you start

- `docs/SPEC.md`: what we are building and why. Read it before designing a new feature.
- `docs/STEP-1.md`: current scope (step 1), stages and acceptance criteria. Do not go beyond it.
- `docs/remote-model.html`: a working model of the remote screen and the sounds.

When a decision changes, update `docs/SPEC.md` in the same commit.

## Product rules

1. Simplicity wins. Nothing may add a step before the first click.
2. We play as a team: no scores or rankings for individuals.
3. The remote has only the big button, "Cofnij" (undo) and "Pauza" (pause).
4. After an action the shape of the piece changes, not its colour. Only a pause turns the pieces over to their grey side.
5. Only the device where the action was made plays a sound, after an `ack` from the brain.
6. No assumptions about the user's network, domain or hardware.
7. Photos never leave the home network. No telemetry.
8. One interface for every role and every screen size: the same things in the same places, with the same behaviour. All the states are in the table "Screens and states" in `docs/SPEC.md`; change it together with `app/web/screens.js`.

## Technical rules

- Python with FastAPI. Pages in plain HTML, CSS and JS (ES modules), with no build step and no CDN.
- Game state is derived from `events.jsonl`. We only append to that file, and an undo is a new event.
- Every action and every photo has an identifier assigned on the device. Sending it again never creates a duplicate.
- Game logic (`app/game.py`) knows nothing about the network, files or the clock. It receives the time as an argument.
- The container never accesses a camera. The browser does that.
- Interface texts live only in `app/web/i18n/pl.json`.
- Write code (names, comments, log and test messages) and documentation in English. The interface and commit messages are in Polish.
- Write prose without filler and without typographic dashes, quotes or ellipses; for Polish texts, use the `stop-slop` skill.
- A new dependency needs a justification in the commit message.

## Workflow

- Test first, then code, at least for `app/game.py`.
- Small commits, one topic per commit.
- After each stage in `docs/STEP-1.md`, stop and give a short list of things to check on a real phone. Do not say that something works on a phone if only a test browser has checked it.
- Do not commit `data/`, certificates or keys.

## Commands

- Run: `uv run python -m app`, then open `http://COMPUTER-ADDRESS:8080` on the phone. `PORT` changes the port, `DATA_DIR` the data folder (`data/` by default).
- Tests: `uv run pytest`. Browser tests use Chromium, Chrome or Edge, and are skipped if none is available.
- Image: `docker build -t puzlaro .`, then `docker run -p 8080:8080 -v puzlaro:/data puzlaro`. Not verified yet, because stage A was built without Docker.
