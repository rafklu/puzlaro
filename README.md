# Puzlaro

A game screen for solving jigsaw puzzles together. Everyone presses a big puzzle piece on their phone after placing a piece on the table. Puzlaro counts the pieces, measures the time and takes photos of the table, so that later you can see how the picture grew and which areas were the hardest.

It runs on a computer in your home and opens in an ordinary browser. You need no account, and your photos are not sent to the internet.

> The interface is in Polish. Counting, photos and statistics work now. The puzzle shelf, voice commands and the map of the hardest areas are planned in `docs/SPEC.md`.

## Start in 5 minutes

You need a computer that stays on during the game, with [Docker](https://docs.docker.com/get-started/get-docker/) installed and running. It can be a laptop, a home server, a NAS or a Raspberry Pi with a 64-bit system.

**1. Start Puzlaro.** Paste this into a terminal (PowerShell on Windows):

```
docker run -d --name puzlaro --restart unless-stopped -p 8080:8080 -v puzlaro:/data ghcr.io/rafklu/puzlaro
```

**2. Find the address of this computer** in your home network. It looks like `192.168.1.20`.

| System | Where |
|---|---|
| Windows | run `ipconfig`, look for "IPv4 Address" |
| macOS | System Settings, Wi-Fi, Details next to your network |
| Linux | run `hostname -I`, take the first address |

**3. Open it on your phone**, connected to the same Wi-Fi: `http://192.168.1.20:8080`, with your address in place of this one.

**4. Accept the warning, once on each phone.** The browser does not know the certificate that Puzlaro has just made for your home. In Safari choose "Show Details" and then "visit this website", in Chrome "Advanced" and then "Proceed".

**5. Press "Klikam"** (I'm clicking) **and then "Układamy"** (let's play). The game is on.

## How to play

- After placing a piece, press the big blue piece. "Cofnij" takes back your last press, "Pauza" stops the game for everyone.
- **More players:** they can open the same address and choose "Klikam" before you start, or join later. For that press "Pauza" and let them scan the QR code.
- **Photos of the table:** on another phone or a laptop choose "Jestem kamerą" (I'm a camera) and aim it at the table. It is best to do it before the start: the picture is already there. Connect the phone to a charger and leave the page open. Puzlaro takes a photo after each piece and every 20 seconds when nobody presses anything.
- **Just watching:** "Tylko patrzę" shows the time, statistics and the QR code.
- **On a laptop** the space bar counts a piece and Backspace takes it back.
- **The end:** press "Pauza" and then "Zakończ grę" twice.

It is worth adding the page to the home screen of the phone (in Safari: Share, Add to Home Screen). It then opens like an app, on the whole screen.

## Your games and photos

They are in the Docker volume `puzlaro`. This copies them to a folder named `games`:

```
docker cp puzlaro:/data/games games
```

If you prefer an ordinary folder from the beginning, download [`compose.yml`](compose.yml) to an empty folder and run `docker compose up -d` there instead of the command from step 1. Games and photos are then in `data/games` next to it.

A long game with a phone as a camera can take a few gigabytes.

## Update, stop, remove

```
docker pull ghcr.io/rafklu/puzlaro
docker rm -f puzlaro
```

Then run the command from step 1 again. Your games, photos and the certificate stay in the volume. With `compose.yml` it is `docker compose pull` and `docker compose up -d`.

`docker stop puzlaro` stops it, `docker start puzlaro` starts it again. `docker volume rm puzlaro` deletes all games and photos for good.

## When something does not work

- **The phone does not open the address.** Check that it is in the same Wi-Fi as the computer, and not in the guest network, which often separates devices from each other. On Windows allow Docker through the firewall when the system asks.
- **It opens on the computer, but not on the phone, and you use Rancher Desktop on Windows.** Installed for one user only, it opens ports just for the computer itself. Install it for all users, with administrator rights, or use Docker Desktop.
- **Port 8080 is already in use.** Change the first number in the command, for example `-p 8090:8080`, and open `http://192.168.1.20:8090`.
- **"Ten adres nie jest obsługiwany"** (this address is not supported). Open the address of the computer from step 2. Names other than local ones work only if you used them the very first time.
- **The camera does not start.** Allow the browser to use it in the settings of the phone, then press the big piece to try again.
- **The black piece "Bez połączenia"** means that the phone has lost the server. You can keep pressing: the pieces will be added when the connection is back.
- **To check a phone,** open "Próba łączności" on the first screen. It tries the connection, the camera and the sound. There you can also install the certificate, so that the warning never comes back.

## Security

Puzlaro is meant for a home network. Anyone in this network can join the game and there are no passwords, so **do not expose it to the internet**.

The certificate authority made on the first start can sign only addresses in a home network, and its key never leaves your data folder. Puzlaro does not collect or send any data.

## For developers

Python with FastAPI, and pages in plain HTML, CSS and JS. With [uv](https://docs.astral.sh/uv/) installed:

```
uv run python -m app
uv run pytest
```

Read `CLAUDE.md` for the rules of the project and `docs/SPEC.md` for the design. To try your own image: `docker build -t ghcr.io/rafklu/puzlaro .` and `uv run python tests/container.py`.

## About the name

*Puzlaro* is Esperanto for "a collection of puzzles": *puzlo* (puzzle) and *-ar-* (collection).

## License

MIT
