# Puzlaro

A game screen for solving jigsaw puzzles together. Everyone presses a big puzzle piece on their phone after placing a piece on the table. Puzlaro counts the pieces, measures the time and takes photos of the table, so that later you can see how the picture grew and which areas were the hardest.

It runs on a computer in your home and opens in an ordinary browser. You need no account, and your photos are not sent to the internet.

> The interface is in Polish. Counting, photos, statistics and the puzzle shelf work now. Scanning barcodes, voice commands and the map of the hardest areas are planned in `docs/SPEC.md`.

## Start in 5 minutes

You need a computer that stays on during the game, with [Docker](https://docs.docker.com/get-started/get-docker/) installed and running, and [Git](https://git-scm.com/downloads). It can be a laptop, a home server, a NAS or a Raspberry Pi with a 64-bit system.

**1. Start Puzlaro.** Paste this into a terminal (PowerShell on Windows):

```
git clone https://github.com/rafklu/puzlaro
cd puzlaro
docker compose up -d
```

The first start builds the app and takes a minute or two. Later it starts at once, also after the computer restarts. Without Git, choose "Code" and "Download ZIP" on GitHub, unpack the file and run the last command in that folder.

**2. Find the address of this computer** in your home network. It looks like `192.168.1.20`.

| System | Where |
|---|---|
| Windows | run `ipconfig`, look for "IPv4 Address" |
| macOS | System Settings, Wi-Fi, Details next to your network |
| Linux | run `hostname -I`, take the first address |

**3. Open it on your phone**, connected to the same Wi-Fi: `http://192.168.1.20:8080`, with your address in place of this one.

**4. Accept the warning, once on each phone.** The browser does not know the certificate that Puzlaro has just made for your home. In Safari choose "Show Details" and then "visit this website", in Chrome "Advanced" and then "Proceed".

**5. Press "Układam"** (I'm solving) **and then "Zaczynamy"** (let's start). The game is on.

## How to play

- After placing a piece, press the big blue piece. "Cofnij" takes back your last press, "Pauza" stops the game for everyone.
- **More players:** they can open the same address and choose "Układam" before you start, or join later. For that press "Pauza" and let them scan the QR code.
- **Photos of the table:** on another phone or a laptop choose "Jestem kamerą" (I'm a camera) and aim it at the table. It is best to do it before the start: the picture is already there. Connect the phone to a charger and leave the page open. Puzlaro takes a photo after each piece and every 20 seconds when nobody presses anything.
- **For the analysis that will come later:** print [four markers](docs/markers.pdf) and put them in the corners of the mat. The camera then says how many it sees. Without them everything else works the same.
- **Just watching:** "Tylko patrzę" shows the time, statistics and the QR code.
- **Your puzzles:** "Półka" (the shelf) on the first screen shows your collection. "Dodaj" adds a puzzle: show the barcode of the box to the camera, or take a photo of the box and choose the number of pieces. "Wybierz do gry" on its card chooses it for the next game, and after a game "Które to puzzle?" says what it was. A puzzle that you have not finished is chosen by itself. You can skip all this and just play.
- **What you made:** after the end choose "Sfotografuj puzzle" on any phone and take a photo of the table. It is later on the card of the puzzle.
- **On a laptop** the space bar counts a piece and Backspace takes it back.
- **The end:** press "Pauza" and then "Zakończ grę" twice.

It is worth adding the page to the home screen of the phone (in Safari: Share, Add to Home Screen). It then opens like an app, on the whole screen.

## Your games and photos

They are in the folder `data/games` inside `puzlaro`, as ordinary files. The shelf is next to them, in `data/puzzles`. To make a backup or to move to another computer, copy the whole `data` folder. It also has the certificate, so the phones will not ask again. Do not give this folder to anyone else: the key of the certificate is in it.

A long game with a phone as a camera can take a few gigabytes.

## What goes to the internet

Only barcodes. When you show a box that is not on your shelf, Puzlaro asks the free database [UPCitemdb](https://www.upcitemdb.com) about its number, and the phone downloads the picture of the box from the shop that the database names. Your photos and games never leave your home.

To turn it off, make a file named `.env` next to `compose.yml` with the line `BARCODE_LOOKUP=off` and run `docker compose up -d`. With `docker run` add `-e BARCODE_LOOKUP=off`, on Proxmox VE put the line in `/etc/puzlaro.env` in the container and restart it. The camera then still finds the boxes from your own shelf.

## Update, stop, remove

Run these commands in the folder `puzlaro`. This updates it, and your games, photos and the certificate stay:

```
git pull
docker compose up -d --build
```

`docker compose down` stops it and `docker compose up -d` starts it again. To remove it, stop it and delete the folder, together with all games and photos.

## Without cloning

Every release is also a ready-made image for `amd64` and `arm64`. This one command starts it, and the data is then in a Docker volume:

```
docker run -d --name puzlaro --restart unless-stopped -p 8080:8080 -v puzlaro:/data ghcr.io/rafklu/puzlaro
```

To update it, run `docker pull ghcr.io/rafklu/puzlaro`, `docker rm -f puzlaro` and the command above again. `docker cp puzlaro:/data/games games` copies the games to an ordinary folder.

## On Proxmox VE

A server with Proxmox VE 8.4 or 9 and an Intel or AMD processor does not need Docker. One command makes a small container with Debian and installs Puzlaro in it.

> This works from the first release on. While the [list of releases](https://github.com/rafklu/puzlaro/releases) is empty, the command ends with the error 404.

In the Proxmox panel choose your server, open "Shell" and paste this:

```
bash -c "$(curl -fsSL https://github.com/rafklu/puzlaro/releases/latest/download/proxmox.sh)"
```

The script shows the settings, asks for a yes and at the end prints the address to open on a phone. From there follow step 3 above. The container has 1 processor core, 512 MB of memory and a 20 GB disk, and it starts together with the server.

The script runs as root on your server. To read it first, and to see the settings that you can change:

```
curl -fsSLO https://github.com/rafklu/puzlaro/releases/latest/download/proxmox.sh
less proxmox.sh
PUZLARO_DISK=50 bash proxmox.sh
```

Run the commands below in the same "Shell", with the number of your container in place of 105.

- **Update:** `pct exec 105 -- /usr/bin/puzlaro-update`, when nobody is playing. It also updates Debian. If the new version does not start, the previous one comes back. Your games, photos and the certificate stay.
- **Backup:** an ordinary Proxmox backup of the container has everything. The key of the certificate is in it too, so do not give it to anyone else.
- **More space:** `pct resize 105 rootfs +20G`.
- **Logs:** `pct exec 105 -- journalctl -u puzlaro`. They need the option "nesting", which the script turns on, so leave it on.
- **Removal, together with all games and photos:** `pct stop 105` and then `pct destroy 105`.

Give the container a fixed address in your router, so that the phones find it every time. There are no passwords, so **do not expose it to the internet**.

## When something does not work

- **The phone does not open the address.** Check that it is in the same Wi-Fi as the computer, and not in the guest network, which often separates devices from each other. On Windows allow Docker through the firewall when the system asks.
- **It opens on the computer, but not on the phone, and you use Rancher Desktop on Windows.** Installed for one user only, it opens ports just for the computer itself. Install it for all users, with administrator rights, or use Docker Desktop.
- **Port 8080 is already in use.** Make a file named `.env` next to `compose.yml` with the line `PUZLARO_PORT=8090`, run `docker compose up -d` again and open `http://192.168.1.20:8090`.
- **"permission denied" on Linux.** Put `sudo` before the `docker` commands, or add yourself to the group `docker`.
- **"Ten adres nie jest obsługiwany"** (this address is not supported). Open the address of the computer from step 2. Names other than local ones work only if you used them the very first time.
- **The camera does not start.** Allow the browser to use it in the settings of the phone, then press the big piece to try again.
- **The black piece "Bez połączenia"** means that the phone has lost the server. You can keep pressing: the pieces will be added when the connection is back.
- **To check a phone,** choose a role and open "Próba łączności", before the start of a game. It tries the connection, the camera and the sound. There you can also install the certificate, so that the warning never comes back.

## Security

Puzlaro is meant for a home network. Anyone in this network can join the game and there are no passwords, so **do not expose it to the internet**.

The certificate authority made on the first start can sign only addresses in a home network, and its key never leaves your data folder. Puzlaro does not collect or send any data.

## For developers

Python with FastAPI, and pages in plain HTML, CSS and JS. With [uv](https://docs.astral.sh/uv/) installed:

```
uv run python -m app
uv run pytest
```

Read `CLAUDE.md` for the rules of the project and `docs/SPEC.md` for the design. To try the image: `docker build -t ghcr.io/rafklu/puzlaro .` and `uv run python tests/container.py`. The trial clones the last commit and follows this README. `uv run python tests/lxc.py` tries out the installation for Proxmox, also with Docker.

## About the name

*Puzlaro* is Esperanto for "a collection of puzzles": *puzlo* (puzzle) and *-ar-* (collection).

## License

MIT
