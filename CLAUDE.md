# Puzlaro

A jigsaw puzzle chronicle and an app for solving puzzles as a team. It remembers which puzzles we have and which we have already solved, counts placed pieces, takes photos of the table and shows which areas were the hardest. It runs as a container that anyone can host at home.

## Before you start

- `docs/SPEC.md`: what we are building and why. Read it before designing a new feature.
- `docs/STEP-3.md`: current scope (step 3, the analysis), stages and risks. Do not go beyond it. The finished steps are in `docs/STEP-1.md` and `docs/STEP-2.md`.
- `docs/remote-model.html`: a working model of the remote screen and the sounds.

When a decision changes, update `docs/SPEC.md` in the same commit.

## Product rules

1. Simplicity wins. Nothing may add a step before the first click.
2. We play as a team: no scores or rankings for individuals.
3. The remote has only the big button, "Cofnij" (undo) and "Pauza" (pause).
4. After an action the shape of the piece changes, not its colour. Only a pause makes the whole board grey.
5. Only the device where the action was made plays a sound, after an `ack` from the brain.
6. No assumptions about the user's network, domain or hardware.
7. Photos never leave the home network. No telemetry. Only a barcode that is not on our shelf is looked up on the internet, and that can be turned off.
8. Every place on the screen has one task and every colour one meaning, see "Look" in `docs/SPEC.md`. A button is a piece of the jigsaw with a word: no icons and no new kinds of elements.
9. One interface for every role and every screen size: the same things in the same places, with the same behaviour. All the states are in the table "Screens and states" in `docs/SPEC.md`; change it together with `app/web/screens.js`.

## Technical rules

- Python with FastAPI. Pages in plain HTML, CSS and JS (ES modules), with no build step and no CDN.
- Game state is derived from `events.jsonl`. We only append to that file, and an undo is a new event.
- Every action and every photo has an identifier assigned on the device. Sending it again never creates a duplicate.
- Game logic (`app/game.py`) and the rules of the shelf (`app/shelf.py`) know nothing about the network, files or the clock. They receive the time as an argument.
- The container never accesses a camera. The browser does that.
- Interface texts live only in `app/web/i18n/pl.json`.
- Write code (names, comments, log and test messages) and documentation in English. The interface is in Polish.
- Commit messages are in English: one short title in the imperative, such as "Fix taps on the camera picture". No body, no trailers.
- Write prose without filler and without typographic dashes, quotes or ellipses; for Polish texts, use the `stop-slop` skill.
- A new dependency needs a justification in a comment in `pyproject.toml`.

## Workflow

- Test first, then code, at least for `app/game.py` and `app/shelf.py`.
- Small commits, one topic per commit.
- Before changing the layout of screens, check not only that they are consistent but how they are used: is what people press often under the thumb, what appears in the same place after every tap, and can every choice be taken back.
- After each stage in `docs/STEP-1.md`, stop and give a short list of things to check on a real phone. Do not say that something works on a phone if only a test browser has checked it.
- Do not commit `data/`, certificates or keys.
- The repository is public. The maintainer commits as `rafklu` with the GitHub noreply address from `.gitconfig`, never with a real name or a private e-mail. Turn it on once in every clone: `git config --local include.path ../.gitconfig`. Before the first commit, check it with `git config user.email`.

## Commands

- Run: `uv run python -m app`, then open `http://COMPUTER-ADDRESS:8080` on the phone. `PORT` changes the port, `DATA_DIR` the data folder (`data/` by default), and `BARCODE_LOOKUP=off` turns off the questions to the database.
- Data of a game: `uv run python -m app.report` says whether the last game with photos is good enough for the analysis. `uv run python docs/markers.py` makes the page with markers.
- Tests: `uv run pytest`. Browser tests use Chromium, Chrome or Edge, and are skipped if none is available.
- Image: `docker build -t ghcr.io/rafklu/puzlaro .`, then `uv run python tests/container.py` clones the last commit, follows the README and plays a game against the real container (`PUZLARO_PORT` when port 8080 is taken).
- Proxmox: `uv run python tests/lxc.py` packs the last commit and tries out `proxmox/*.sh` in Debian containers with Docker (a name from `PARTS` runs one part). `uv run python proxmox/pack.py dist` makes the files of a release.
- GitHub runs the tests, tries out the image for `amd64` and `arm64` and the Proxmox installation on every push. A tag like `v0.1.0`, the same as the version in `pyproject.toml`, also publishes the image and a release, so tag only when the user asks for a release.
