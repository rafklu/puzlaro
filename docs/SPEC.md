# Puzlaro: specification

Design decisions: what we are building and why. The scope of current work is in `docs/STEP-1.md`.

The "brain" is the container. "Remote", "camera" and "display" are device roles.

The interface is in Polish, so this document quotes its labels in Polish:

| Label | Meaning |
|---|---|
| "Zaczynamy" | let's start: starts a game |
| "Cofnij" | undo |
| "Pauza" | pause |
| "Wznów" | resume |
| "Zakończ grę" | end the game |
| "Zmień rolę" | change the role of this device |
| "Gramy dalej" | return to the game |
| "Trwa gra" | a game is in progress |
| "Układam" | I'm solving: join as a remote |
| "Jestem kamerą" | I'm a camera: join as a camera |
| "Tylko patrzę" | just watching: join as a display |
| "Brak kamery" | no camera |
| "Pokaż statystyki" | show statistics |
| "Pokaż kod QR" | show the QR code |

## Goal

We solve jigsaw puzzles as a team. We want to see what strategy we used and which areas of the picture were the hardest and the easiest. In the long run this should help us judge how hard a new puzzle is before we solve it.

The second goal is a chronicle of the collection: we want to know which puzzles we have, which we have already solved and what was on them.

Each click means that a piece has been placed and triggers a photo of the table. We do not detect which piece someone placed. From the series of photos we reconstruct when each spot in the picture was filled.

## Principles

- **Simplicity and convenience matter most.** From taking out the phone to the first piece there are three moves: open the app, choose what this device does ("Układam"), press "Zaczynamy". The puzzle can be assigned later. A feature that adds another step before the first click is moved to after the game or happens by itself.
- **The game belongs to the brain, not to a device.** A phone may run out of battery and the game goes on.
- **No device is mandatory.** One phone is enough to play. Each additional device only adds data.
- **We work as a team.** No scores, buttons or rankings for individuals.
- **The remote has three things:** the big button, "Cofnij" and "Pauza". Nothing more. They always fill the whole screen, without scrolling. During a pause the big button shows the QR code, "Pauza" gives way to "Zmień rolę", "Cofnij" to "Wznów", and "Zakończ grę" appears.
- **Data stays at home.** Photos do not leave the home network and do not go into git.
- **Raw photos and events are kept forever.** The analysis can always be recomputed.
- **Anyone can run it at home.** A ready-made container image, one command, settings in the browser. No assumptions about the author's network, domain or hardware.
- The interface is in Polish, with all texts in one file so that English can be added.

## Architecture

A Docker container (the "brain") runs on any infrastructure the user has: a home server, NAS, mini PC, Raspberry Pi or laptop. It serves one web app, keeps the puzzle shelf and the game state, and stores the data. All devices are ordinary browsers that open the same address.

On each device the user chooses what it helps with:

| Role | What it does | Typical device |
|---|---|---|
| Remote, any number | click, undo, pause | phone, laptop keyboard |
| Camera, any number | takes photos when the brain asks, optionally listens for voice commands | phone on a tripod, laptop, USB camera |
| Display, any number | piece count, timer, QR code for guests, warnings | laptop, tablet |

One device can be a camera, a remote and a display at the same time, e.g. a laptop with its space bar.

**The container never accesses a camera itself.** Every camera joins through a browser.

### Configurations that must work

| Set | Result |
|---|---|
| 1 phone in the hand | times and pace, no map |
| 1 phone on a tripod | full data: camera and voice commands (step 4). Until then, only photos every 20 s |
| 2 phones | full data: remote and camera |
| laptop with a camera and a phone | full data and a display on a large screen |
| laptop alone | full data: camera and the space bar as a click |
| many remotes and cameras | full data, fewer obscured spots |

### Address and HTTPS

HTTPS is needed from step 1. Without it the browser provides no camera, no microphone and no screen wake lock.

- **Our own certificate by default.** The container creates it on first run. The user accepts the browser warning once per device, as with Synology. This lets the app work on any network without a domain.
- **Optional certificate import** in the settings (key and certificate), e.g. from Let's Encrypt for the user's own domain. There is no warning then.
- **An iPhone does not need the certificate installed.** Checked on 2026-12-26 in Safari 27.2: once the warning is accepted, WebSocket, SSE with POST, the camera (3024 x 4032) and a sound played 1.5 s after the tap all work. Installing the certificate from the "Zaufaj temu serwerowi" (trust this server) screen only removes the warning, so it stays optional. The app opened from the home screen icon shows no warning and gets WebSocket, SSE with POST and the camera at the same resolution, with the certificate installed and after it was removed.
- **WebSocket is the main channel.** The client keeps SSE and plain POST as a fallback, because older reports say that Safari rejected a WebSocket with such a certificate and we have checked only one version.
- **The address sets itself.** The container does not know the host's address on the network, but learns it from the first visit. The start page works over HTTP, reads the address it was opened under, creates a certificate for it and redirects to HTTPS. The same address goes into the QR code. Exception: if someone opens the page through `localhost` on the computer running the container, a QR code with that address will not work on a phone. The app then asks once for the computer's network address, in place of the QR code, and shows where to find it. The `HOST_ADDR` variable remains only as an emergency option.
- The certificate is issued by a local certificate authority (CA) created in the container, separate for each installation. We never build the key into the image.
- **The CA can sign only local addresses** (private networks, `.local`, `.lan` and similar) and the name under which the app was first opened. Someone who steals the key cannot use it to impersonate a bank. The app will not open under any other name.
- **One port for HTTP and HTTPS.** The server recognises the connection type by the first byte. The container does not know which port the user exposed it on, so it redirects to the same address and port, changing only `http` to `https`.
- When the server gets a new address, we add it to the certificate. Phones without the CA installed will then see the warning once more.
- Through `localhost` the page works over HTTP, because the browser treats that address as secure anyway.

### Distribution

- **A clone is enough.** The repository is public. Whoever clones it runs `docker compose up -d` and plays: `compose.yml` builds the image from the cloned files, so it needs no registry, account or settings. The data is in the folder `data` of the clone, which Git ignores, so `git pull` and `docker compose up -d --build` update the app and leave the games.
- Every release is also a public image for `amd64` and `arm64`, with version numbers, for those who prefer one `docker run` command without cloning.
- **Proxmox VE has its own way, with one command from a release.** `proxmox/create.sh` makes an unprivileged Debian 13 container (LXC), and `proxmox/install.sh` installs the app in it as a systemd service, without Docker. The program is in `/opt/puzlaro` and belongs to root, the data is in `/var/lib/puzlaro`. On the server the script only adds this container and the Debian template.
- `puzlaro-update` in that container prepares the new version next to the old one, switches to it and checks if it answers. If not, the previous version comes back, and after an interrupted update the next run brings it back first. It never writes to the data folder.
- The files of a release have checksums: the script knows the one of the package, `install.sh` the one of `uv`, and `uv.lock` those of the libraries.
- GitHub builds the image on every push, clones the repository like a stranger and plays a short game against the real container on both platforms: first visit, certificate, pieces, a photo, a restart and an update. Only a version tag publishes it, under the version number and as `latest`.
- GitHub also tries out the Proxmox installation on every push: with updates that break or get killed, with stand-ins for the commands of Proxmox, and in a real unprivileged LXC container made from the Debian template of Proxmox. None of this is a Proxmox server, so a change in `create.sh` needs a trial on a real one.
- The app in the container does not run as root. It takes over the owner of the data folder, so the photos belong to the person who made the folder.
- First opening: the address and certificate set themselves up, and then "Zaczynamy" is available right away. No mandatory fields or accounts.
- Other settings are in the app: voice commands, sounds, own certificate, optional PIN.
- Updating the image does not touch the data. The data format has a version number and migrations.
- No telemetry. The only outside connection is the lookup of a barcode that is not on our shelf. The database gets the number alone, from the server. The phone then downloads the picture of the box from the shop named in the answer, and the shop sees the address of the home and of the app. `BARCODE_LOOKUP=off` turns the lookup off, and without it no picture is downloaded either.
- The app is meant for a local network. The README must warn against exposing it to the internet.
- The speech model is in the image, so voice works without the internet. The licences of the model must be checked before publication. The libraries used now have MIT, BSD, Apache and PSF licences.

### Communication

- WebSocket in both directions: clicks, state, commands, heartbeat.
- The brain refuses messages sent by other websites open in the same browser.
- Photos go separately, over HTTP POST, so that a large file does not block commands. Audio in voice mode also uses a separate connection.
- Every click and every photo has its own identifier assigned on the device. Sending it again never creates a duplicate.

| Direction | Message | Meaning |
|---|---|---|
| remote → brain | `click`, `undo`, `pause`, `resume` | player actions |
| brain → device | `welcome` | the device's sound number, clock correction, current state |
| brain → device | `ack` | the action with the given identifier has been carried out; only then does the sound play |
| brain → everyone | `state` | game identifier, piece count, timer, pause, camera status |
| brain → cameras | `take_photo` | photo number and reason: `click` or `idle` |
| device → brain | `hello`, `heartbeat` | role, permanent device identifier, identifiers of unconfirmed actions, heartbeat |
| device → brain | `start`, `finish` | starting and ending a game |

### Behaviour

- **First the role, then the start.** Every device chooses its role as soon as the app is open. Then it waits, and a camera already shows its picture, so there is time to aim it at the table. When somebody presses "Zaczynamy", the game opens, the timer starts and all the waiting devices enter it together in their roles. Every role but the display can start the game.
- After the end the devices keep their roles and wait for the next game. The role is forgotten after 6 hours, or when the app is opened again during another game.
- A game can start without choosing a puzzle, and the puzzle can be assigned later.
- Only one game runs at a time. Anyone who opens the app during a game sees "Trwa gra" and chooses the same three roles, "Układam", "Jestem kamerą" or "Tylko patrzę", and enters at once.
- **The shelf is optional.** "Półka" is on the first screen, and whoever does not care about it plays as before. The collection is a jigsaw that scrolls: every puzzle lies on four joined pieces, first those in progress, then not solved, solved and given away.
- A puzzle is added with a photo of the box and the number of pieces: 500, 1000 and 1500 with one tap, others on a form, after a tap on the photo. The name and the rest can be typed later. The phone makes the photo smaller before it sends it.
- "Zaczynamy" always starts a game. "Wybierz do gry" on the card only says which puzzle it is: the one that is on, otherwise the next one, and every device shows its name and photo. On the card of the chosen puzzle the same place has "Cofnij wybór", and the next game is again without a puzzle. After a game without a puzzle "Które to puzzle?" says what it was, and "Cofnij" takes the answer back.
- **A puzzle that is not finished waits on the table**, so it is chosen for the next game by itself, also after a restart. Its photo and name are on the screen before the start. "Cofnij wybór" on its card or another puzzle changes that.
- A puzzle can take many games. Its pieces add up, and it becomes solved when an ended game brings them to 95% of the number on the box, because some clicks are always missed. "Ułożone wcześniej" on the form says the same by hand. The next game then counts from the beginning.
- "Wyzeruj wynik" in the details counts from zero, for example after a game started by mistake. When the puzzle is in progress, only this attempt is forgotten and earlier results stay. Otherwise the whole history is. The middle says what will be gone before the second tap. The forgotten games get an entry `discard` in their logs and count nowhere, but the logs and the photos stay. A game that is on has to end first.
- **The same screen reads the barcode of the box by itself**, without a button. The order of the search:
  1. Our own shelf. The card of the puzzle opens, and after "Które to puzzle?" this is the answer.
  2. The database UPCitemdb. The screen "what the barcode says" shows the picture, the name and the number of pieces, and "Dodaj" puts the puzzle on the shelf. "Zmień dane" does the same and opens the form, because shops write names in many ways. When only the number of pieces is not known, the usual question follows.
  3. The photo, as without a barcode. The code is kept, so next time the shelf knows this box.
- The phone reads the code and decides what the answer of the database means. The server only passes the question on, because the database lets no other page read its answers. It is free and without an account, up to 100 questions a day and 6 a minute from one home. On 26 December 2026 it knew 10 of 23 boxes that we tried, 7 with a picture that still works.
- A puzzle in the database is one with "puzzle" in its category or title, because some are in "Games" and some have no category. The name is what stays of the title without the maker, the number of pieces and the words that every puzzle has.
- The same code has to be read twice in a row, so that one bad look does not find a wrong puzzle. After "Wróć" the same box is not looked up again.
- The barcode of the box can be typed on the form. A wrong digit shows at once, because the last one is calculated from the others.
- "Usuń z półki" moves the puzzle aside on the disk. Its games and photos stay.
- Guests join with a QR code. In a pause it is on every screen, and during the game the display shows it after "Pokaż kod QR".
- The brain assigns the time. A click sent after a lost connection carries the phone's time, corrected by the clock difference established when connecting.
- **After a game any device can take a photo of what we made.** "Sfotografuj puzzle" is on the screen before the next game, in every role, for 6 hours after the end, also when the game closed by itself. Then "Próba łączności" comes back to that place. The photo is at once on the screen of whoever took it, so a bad one is replaced with "Zrób nowe", and the button becomes "Zobacz ułożone", and on the others it is the background of the last result. It waits for a lost connection like the photos of the table.
- Later the photo is behind "Zobacz ułożone" on the card of the puzzle. When there is none, "Sfotografuj puzzle" is in the same place, so a puzzle left on the table can also be photographed the next day. A puzzle solved over several evenings can have one from each, and the newest is shown. Earlier ones stay on the disk. A puzzle without a photo of the box shows this one instead.
- A photo is taken 1.5 s after a click, so that the hand is out of the frame. Clicks that fall within that window share one photo.
- When idle, a photo is taken every 20 s, even if there is no remote. A pause gets one photo, 1.5 s after it begins, and then none. A game ends from a pause, so its last piece always has a photo. A camera that has just joined takes its first photo at once.
- The camera uses the highest resolution the browser gives: a photo from the sensor where that is bigger than the live picture, otherwise a frame of the live picture. The resolution is in the log.
- A photo waits on the device until the brain has it, also after a reload. In small print on its picture the camera shows the number of photos of the game, and how many are waiting if there is more than one.
- The phone looks for the four markers of the mat in every photo and sends where they are. Without markers nothing changes.
- When less than 300 MB is left on the disk, photos are refused, so that the log of the game always has room. The warning comes much earlier: when there may be too little space for a photo of 3 MB after every piece that is left.
- "Cofnij" removes the last click from this device, not someone else's. The photo stays.
- "Pauza" works for everyone. "Wznów" and the space bar resume the game and do not count a piece.
- The large timer shows the time since the last piece, the same on every device, and "Cofnij" restores the previous one. The display adds the total game time in small print.
- **During a game every role has the same screen.** A role decides only three things: whether the device counts pieces, whether the live picture is under the big piece, and what small note it adds. A device counts pieces when it is a remote, or a camera with a way to count: the space bar of a laptop once it has been used, and later voice commands. Only such a device can undo, pause and end the game. All the states are in "Screens and states".
- "Zakończ grę" is there only during a pause. It turns red and asks once more, because an ended game cannot be resumed.
- On a computer the space bar counts a piece and Backspace undoes it, wherever the focus is. This works on the remote and on the camera, which also shows the piece count, so a laptop alone is enough to play. A hint about the space bar is shown until it is used for the first time.
- **A double tap is one tap.** Just after a screen changes, a tap in the same place as the one before does nothing. Otherwise the second half of it would press what has just appeared under the finger: "Zaczynamy" after "Układam", "Na pewno?" after "Zakończ grę", "Cofnij" after "Wznów".
- "Cofnij" does not work when this device has nothing to take back.
- "Zmień rolę" leads from a role to the choice of roles. Devices that do not count pieces always have it, the others only during a pause. The system "back" gesture does the same, but an app opened from the home screen icon on an iPhone has none, so no screen may depend on it.
- A pause that arrives late is ignored if someone has placed a piece in the meantime. A late click always counts, also when it crossed with a pause.
- After 30 minutes without a click the game closes. The next click resumes it and counts a piece. Someone who opens the app later sees "Gramy dalej" next to "Zaczynamy" after choosing a role. Starting a new game ends the closed one, and late clicks still reach its log. The puzzle stays on the shelf as "in progress" and can be continued another day.
- A game in which nobody has clicked yet does not close by itself. A device with "Zakończ grę" closes it; when there is only a camera, it changes its role to the remote for that.
- When a camera stops responding for 10 s, one of the pieces disappears from every screen, and "Brak kamery" appears in its place. There is no sound. The warning goes away when the camera returns or another phone becomes a camera. A device that chose another role is not missed.
- The display is only for watching and cannot change the game. During the game it can show statistics or the QR code in the middle. The statistics are about the whole team: average time per piece, the fastest piece, the longest break and pieces in the last 10 minutes, all in play time.
- After a lost connection the device returns by itself, remembers its role and sends pending clicks and photos.
- A device without a connection to the brain shows it on every screen: one of its pieces turns into a black hole with "Bez połączenia". In a pause the message is in the middle, in place of the QR code.
- Without a connection, the piece count and the shape on the remote change immediately. Sounds for late acknowledgements are not played.

### Screens and states

What is on each screen in each state. A test reads this table and compares it with `app/web/screens.js`, so both must be changed together.

- `"..."` is a button, `text "..."` only informs, and `hole "..."` is a black hole with a warning.
- "Counts pieces" is a remote and a camera that also counts. "Only photos" is a camera without a way to count.
- "No connection" is a lost connection between this device and the brain.

| Screen | State | Top left | Top right | Middle | Bottom left | Bottom right |
|---|---|---|---|---|---|---|
| choice of roles | no game | empty | "Półka" | "Układam" | "Jestem kamerą" | "Tylko patrzę" |
| choice of roles | puzzle chosen | empty | "Półka" | "Układam", chosen puzzle | "Jestem kamerą" | "Tylko patrzę" |
| choice of roles | ended game | empty | "Półka" | "Układam", last result | "Jestem kamerą" | "Tylko patrzę" |
| choice of roles | waiting game | empty | "Półka" | "Układam", last result | "Jestem kamerą" | "Tylko patrzę" |
| choice of roles | game | empty | "Półka" | "Układam" | "Jestem kamerą" | "Tylko patrzę" |
| choice of roles | camera missing | empty | hole "Brak kamery" | "Układam" | "Jestem kamerą" | "Tylko patrzę" |
| choice of roles | no connection | empty | hole "Bez połączenia" | "Układam" | "Jestem kamerą" | "Tylko patrzę" |
| counts pieces, only photos | before the start | "Zmień rolę" | "Półka" | "Zaczynamy", ready cameras | "Próba łączności" | empty |
| counts pieces, only photos | before the start, little space | "Zmień rolę" | "Półka" | "Zaczynamy", little space | "Próba łączności" | empty |
| counts pieces, only photos | before the start, puzzle chosen | "Zmień rolę" | "Półka" | "Zaczynamy", chosen puzzle, ready cameras | "Próba łączności" | empty |
| counts pieces, only photos | before the start, ended game | "Zmień rolę" | "Półka" | "Zaczynamy", last result, ready cameras | "Sfotografuj puzzle" | "Które to puzzle?" |
| counts pieces, only photos | before the start, ended game with a photo | "Zmień rolę" | "Półka" | "Zaczynamy", last result, ready cameras | "Zobacz ułożone" | "Które to puzzle?" |
| counts pieces, only photos | before the start, game of another day | "Zmień rolę" | "Półka" | "Zaczynamy", last result, ready cameras | "Próba łączności" | "Które to puzzle?" |
| counts pieces, only photos | before the start, ended game with a puzzle | "Zmień rolę" | "Półka" | "Zaczynamy", last result, ready cameras | "Sfotografuj puzzle" | empty |
| counts pieces, only photos | before the start, puzzle just named | "Zmień rolę" | "Półka" | "Zaczynamy", last result, ready cameras | "Sfotografuj puzzle" | "Cofnij" |
| counts pieces, only photos | before the start, waiting game | "Zmień rolę" | "Półka" | "Zaczynamy", last result, ready cameras | "Sfotografuj puzzle" | "Gramy dalej" |
| counts pieces, only photos | before the start, no connection | "Zmień rolę" | hole "Bez połączenia" | "Zaczynamy", ready cameras | "Próba łączności" | empty |
| display | before the start | "Zmień rolę" | "Półka" | waiting for the start, ready cameras | "Próba łączności" | empty |
| display | before the start, little space | "Zmień rolę" | "Półka" | waiting for the start, little space | "Próba łączności" | empty |
| display | before the start, puzzle chosen | "Zmień rolę" | "Półka" | waiting for the start, chosen puzzle, ready cameras | "Próba łączności" | empty |
| display | before the start, ended game | "Zmień rolę" | "Półka" | waiting for the start, ready cameras | "Sfotografuj puzzle" | empty |
| display | before the start, ended game with a photo | "Zmień rolę" | "Półka" | waiting for the start, ready cameras | "Zobacz ułożone" | empty |
| display | before the start, game of another day | "Zmień rolę" | "Półka" | waiting for the start, ready cameras | "Próba łączności" | empty |
| display | before the start, ended game with a puzzle | "Zmień rolę" | "Półka" | waiting for the start, ready cameras | "Sfotografuj puzzle" | empty |
| display | before the start, puzzle just named | "Zmień rolę" | "Półka" | waiting for the start, ready cameras | "Sfotografuj puzzle" | empty |
| display | before the start, waiting game | "Zmień rolę" | "Półka" | waiting for the start, ready cameras | "Sfotografuj puzzle" | empty |
| display | before the start, no connection | "Zmień rolę" | hole "Bez połączenia" | waiting for the start, ready cameras | "Próba łączności" | empty |
| counts pieces | game | "Pauza" | empty | timer, piece count | empty | "Cofnij" |
| counts pieces | camera missing | "Pauza" | hole "Brak kamery" | timer, piece count | empty | "Cofnij" |
| counts pieces | no connection | "Pauza" | hole "Bez połączenia" | timer, piece count | empty | "Cofnij" |
| counts pieces | pause | "Zmień rolę" | "Zakończ grę" | QR code | piece count | "Wznów" |
| counts pieces | pause, no connection | "Zmień rolę" | "Zakończ grę" | no connection | piece count | "Wznów" |
| only photos | game | "Zmień rolę" | empty | timer, piece count | empty | empty |
| only photos | camera missing | "Zmień rolę" | hole "Brak kamery" | timer, piece count | empty | empty |
| only photos | no connection | "Zmień rolę" | hole "Bez połączenia" | timer, piece count | empty | empty |
| only photos | pause | "Zmień rolę" | empty | QR code | piece count | text "Pauza" |
| only photos | pause, no connection | "Zmień rolę" | empty | no connection | piece count | text "Pauza" |
| display | game | "Zmień rolę" | empty | timer, piece count | "Pokaż statystyki" | "Pokaż kod QR" |
| display | camera missing | "Zmień rolę" | hole "Brak kamery" | timer, piece count | "Pokaż statystyki" | "Pokaż kod QR" |
| display | no connection | "Zmień rolę" | hole "Bez połączenia" | timer, piece count | "Pokaż statystyki" | "Pokaż kod QR" |
| display | pause | "Zmień rolę" | empty | QR code | piece count | text "Pauza" |
| display | pause, no connection | "Zmień rolę" | empty | no connection | piece count | text "Pauza" |
| shelf | puzzles | "Wróć" | "Dodaj" | puzzles | empty | empty |
| shelf | no puzzles | "Wróć" | "Dodaj" | "Dodaj pierwsze puzzle" | empty | empty |
| shelf | no connection | "Wróć" | hole "Bez połączenia" | puzzles | empty | empty |
| card of a puzzle | no game | "Wróć" | "Zobacz ułożone" | photo, name | "Szczegóły" | "Wybierz do gry" |
| card of a puzzle | no photo of the result | "Wróć" | "Sfotografuj puzzle" | photo, name | "Szczegóły" | "Wybierz do gry" |
| card of a puzzle | already chosen | "Wróć" | "Zobacz ułożone" | photo, name | "Szczegóły" | "Cofnij wybór" |
| card of a puzzle | game | "Wróć" | "Zobacz ułożone" | photo, name | "Szczegóły" | "Wybierz do gry" |
| card of a puzzle | not started yet | "Wróć" | empty | photo, name | "Szczegóły" | "Wybierz do gry" |
| card of a puzzle | game with this puzzle | "Wróć" | empty | photo, name | "Szczegóły" | text "Trwa gra" |
| card of a puzzle | no connection | "Wróć" | hole "Bez połączenia" | photo, name | "Szczegóły" | "Wybierz do gry" |
| details of a puzzle | no game | "Wróć" | "Wyzeruj wynik" | photo, name, games | "Zmień dane" | "Wybierz do gry" |
| details of a puzzle | already chosen | "Wróć" | "Wyzeruj wynik" | photo, name, games | "Zmień dane" | "Cofnij wybór" |
| details of a puzzle | game | "Wróć" | "Wyzeruj wynik" | photo, name, games | "Zmień dane" | "Wybierz do gry" |
| details of a puzzle | game with this puzzle | "Wróć" | empty | photo, name, games | "Zmień dane" | text "Trwa gra" |
| details of a puzzle | not started yet | "Wróć" | empty | photo, name, games | "Zmień dane" | "Wybierz do gry" |
| details of a puzzle | asked once more | "Wróć" | "Na pewno?" | question | "Zmień dane" | "Wybierz do gry" |
| details of a puzzle | no connection | "Wróć" | hole "Bez połączenia" | photo, name, games | "Zmień dane" | "Wybierz do gry" |
| photo of the box | always | "Wróć" | empty | "Zrób zdjęcie" | empty | "Bez zdjęcia" |
| what the barcode says | known | "Wróć" | empty | photo, name | "Zmień dane" | "Dodaj" |
| what the barcode says | no connection | "Wróć" | hole "Bez połączenia" | photo, name | "Zmień dane" | "Dodaj" |
| number of pieces | always | "Wróć" | "500" | "Ile elementów?" | "1000" | "1500" |
| taking the result | always | "Wróć" | empty | "Zrób zdjęcie" | empty | empty |
| photo of the result | known | "Wróć" | empty | photo, name | empty | "Zrób nowe" |
| photo of the result | no connection | "Wróć" | hole "Bez połączenia" | photo, name | empty | "Zrób nowe" |
| connectivity probe | results | "Wróć" | "Certyfikat" | results | "Sprawdź kamerę" | "Zagraj dwa dźwięki" |
| connectivity probe | question about sounds | "Wróć" | "Dwa" | question | "Jeden" | "Żadnego" |

"Ready cameras" is a note with their number, when there are any. "Little space" takes its place on every device when the photos of the game may not fit on the disk. On the camera itself the note says how many markers it sees, but only on a phone that has already seen one. A waiting game is one that closed by itself after 30 minutes. A game of another day ended more than 6 hours ago. An ended game without any pieces counts as no game for "Które to puzzle?". "No connection" on the shelf also means that the brain did not answer. Small notes in the middle do not depend on the state of the game: the camera adds the number of photos, the display the total game time, and a computer a hint about the space bar until it is used. A camera without a picture shows why there is none, in place of the timer or "Zaczynamy". On the computer with the container, opened as `localhost`, "Podaj adres komputera" is in place of the QR code until it knows its address. On the photo of the box a small line says what we know about the barcode: we are looking for it, the database does not have it, or the database does not answer.

### Look

Model of the sounds, colours and motion: `docs/remote-model.html`. It works when opened in a browser. The layout of the pieces has changed since then and is described here.

- **The jigsaw of the remote is the style of every screen.** It is made of equal square pieces and fills a screen of any proportions, without scrolling. A new screen only says what lies on which piece (`app/web/screens.js`). There are no icons or other shapes: a button is a piece with a word.
- **Every place has one task.**

  | Place | Task | Examples |
  |---|---|---|
  | top left | one step out | "Wróć", "Zmień rolę", "Pauza" |
  | top right | things beside the game and warnings | "Półka", "Dodaj", "Zakończ grę", "Brak kamery" |
  | middle | the reason to be on this screen | "Układam", "Zaczynamy", the timer, a photo |
  | bottom left | see more | "Szczegóły", "Pokaż statystyki", "Próba łączności", the piece count |
  | bottom right | the game, under the thumb | "Cofnij", "Wznów", "Gramy dalej", "Wybierz do gry" |

  When a screen asks a question, the answers take the free places, but never the top left one. On the first screen that place is empty, because there is nothing to go back to.
- **Every colour has one meaning.**

  | Colour | Meaning |
  |---|---|
  | blue | the main thing of the screen, always in the middle |
  | yellow | does something: opens, shows, starts, chooses, takes back a piece |
  | light grey, the cardboard | one step out: returns, leaves, ends, stops the game |
  | red | only "Na pewno?", because it cannot be undone |
  | black | a hole: something is missing. Never a button |

  Text on the board without a piece only informs.
- **Every text can be read.** Its contrast with what lies under it is at least 4.5:1, and 3:1 for a button that does not work at the moment. White text is on blue, red, black and the grey board, dark text on yellow, orange and cardboard. Text never lies on a photo as it is: it gets a bar of one colour, or the whole photo gets a blue tint that multiplies its colours, so that no place is lighter than the blue piece. The live picture of a game is the exception, because it has no room for a bar, so its text has a dark outline. A test measures every screen.
- **Where the middle is about a puzzle, it looks the same everywhere**, on the first screen, before the start and in the details: the photo under the blue tint is the background and the name is the biggest text. Before a game a small line above the name says what a tap does ("Układam", "Zaczynamy") or what we wait for. During a game the middle is about time, so it is plain blue, and the middle of a camera is always its live picture.
- **The whole board is grey only when the game is paused.** Everywhere else it is orange, so one look at a phone on the table is enough.
- **"Wróć" goes exactly one screen up**, the same as the "back" gesture of the phone, and is never called anything else. "Pauza" leads out of the game to the pause, where the same place has "Zmień rolę", and that leads to the first screen. "Cofnij" is not a way back: it takes back a piece.
- The camera differs from the other screens only in the big piece: instead of blue it shows the live picture, cut out in its shape, with outlined text on it. The picture on the screen is cropped to a square, and the photo covers more.
- Pages for reading and typing (the certificate, the form of a puzzle, the address of the computer, a wrong address) have a sheet of light pieces joined together in the place of the big piece. It scrolls with the text. The buttons are pieces around it, in the usual places and colours.
- **One style, scaled to the screen.** A laptop and a tablet show exactly the same pieces as a phone, only bigger, with more orange pieces around. No screen has a separate layout for a big display.
- On the remote, the big button is in the middle and looks like four blue pieces joined together. The lines between them start at its edge and are gone after a tenth of its width, so that they do not mix with the text. "Pauza" is one light grey piece at the top left, "Cofnij" one yellow piece at the bottom right, far from each other.
- The timer is the largest text, because the phone lies on the table.
- **After an action the shape of all the pieces changes, also of the orange ones, but not the colours.** Tabs retract, come out on the other side and shift.
- **Only a placed piece changes the shape.** It depends on nothing but the number of pieces placed in all the games of this server, so the background is the same on every device and every screen. Opening the shelf, a page or a new game leaves it as it is, and so does removing a game. "Cofnij" restores the previous shape.
- **A pause turns the pieces over**, all at once and without an animation. They show their grey cardboard side, so it is clear at a glance that the game has stopped. This is the only change of colour. "Wznów" stays yellow, because it leads back to the game. A tap on the QR code does nothing. The piece count lies on the board without a piece of its own, because it only informs. No time is shown during a pause.
- Flat colours, no gradients or shadows, except for the fading lines inside the big button: blue `#1f6fd0` is our piece, yellow `#f2a600` is the controls, orange `#f47230` is the rest of the jigsaw.
- Font: Rubik everywhere, weight 400 for longer texts and 500 for titles, buttons, numbers and everything on the pieces. The files are in `app/web/fonts/`, so nothing is downloaded from the internet. Fredoka, chosen earlier for titles, has no ą, ć, ę, ń, ś, ź and ż. The digits have equal width, so the timer stands still while it counts.
- On the shelf the photo of the box is the main element. It lies on four joined pieces, as the big button of the game, with a blue bar below it, because the middle is always blue. A white line on the bar grows with the pieces and is full when the puzzle is solved. The state is also written in words. In the details the tinted photo is the background of the texts.
- The difficulty map uses shades of one colour, from light (easy) to dark (hard).
- The jigsaw looks the same in the light and the dark theme of the system. Animations are off when the system asks for reduced motion.

### Device sounds

- The brain assigns each device a free sound when it joins, without asking. It can be changed in the settings. From the seventh device on, the sounds repeat at a different pitch.
- **Only the device where the action was made** plays a sound, and only after an `ack` from the brain. The others change shape silently.
- Piece, undo, pause and resume are the same sound in different note patterns. The set is in the remote model.

### Voice mode

For a phone on a tripod, which is awkward to touch. Since nobody is looking at the screen, the phone has to answer with sound.

**It is not a role with a screen of its own.** It is a camera that counts pieces, only with the voice instead of the space bar. It has the same screen, the same buttons in the same places and the same states as a remote, see "Screens and states".

**Situation it is made for:** there is one phone, it lies or stands somewhere near the table, and most of the time nobody sees its screen. Everything done during a game must be possible by voice, and every effect must be heard.

**To be analysed before step 4:** how the confirmations sound. They must be pleasant and not tiresome, although a piece is placed every 12 s on average and a game lasts for hours. The answers below are a proposal. It has to be tried at a real table, together with quieter and rarer variants.

**Commands** (each can be changed):

| Default | Action |
|---|---|
| "bingo" | piece placed |
| "cofnij" (undo) | undo the last piece from this device |
| "pauza" (pause) | pause; said a second time, it resumes the game |

**Responses:**

| Situation | What is heard |
|---|---|
| piece counted | this device's sound |
| every 50 pieces | the number, e.g. "sto pięćdziesiąt" (one hundred and fifty) |
| undo | this device's sound and "Cofnięte, 149" (undone, 149) |
| pause and resume | "Pauza" (pause), "Gramy" (we're playing) |
| problem | e.g. "Nie widzę stołu" (I can't see the table) |

- **No sound means that the piece was not counted.** The confirmation must come in less than a second, or people will repeat the word.
- A piece is confirmed by a sound, not a sentence, because pieces are placed every 12 s on average, and often faster.
- The settings offer a choice: sounds and voice, sounds only, silence.
- The microphone does not listen while the phone itself is speaking. Otherwise "Cofnięte" would trigger "cofnij".
- **Changing a word:** the user says the new word three times, and the app shows how many times it recognised it. It rejects words that are too similar to other commands and words the model does not know. The brain saves the settings, so this is done once.
- **Recognition runs in the brain, locally.** Proposal: Vosk with a small Polish model and a vocabulary limited to the commands. The phone sends audio together with video, under the same camera and microphone permission. We do not use the browser's speech recognition, because it may send audio to the internet and it is not known whether it works together with the camera.
- When several devices hear the same command within about 1 s, it counts once. The one that heard it loudest confirms it.
- We do not record audio.
- A recognised command is an ordinary `click`, `undo` or `pause` from this device.

### Data

```
data/
  puzzles/<id>/
    puzzle.json      name, number of pieces, missing pieces, note, barcode
                     (`ean`), solved earlier, given away (all optional)
    box.jpg          the photo of the box, made smaller by the phone
  puzzles/.removed/  puzzles taken off the shelf, nothing is deleted for good
  games/2026-12-26_1930/
    game.json        format and time zone
    events.jsonl     event log, append-only
    photos/
      0215_z0231_kamera-2.jpg
      0215_z0232_cisza_kamera-2.jpg
      efekt-1.jpg      what we made, taken after the game
```

A photo's name starts with the piece count, and `z0231` is the photo's sequence number in the game. Without it, a photo taken after an undo would overwrite an earlier one. `cisza` marks an idle photo, and `kamera-2` is the camera. The date in the game folder name uses the time zone of the device that started the game.

The puzzle of a game is in the log: in `start` when somebody chose it before the game, or in a later entry `puzzle`. The last one is valid. Whether a puzzle is in progress or solved is never written down, it comes from its games (`app/shelf.py`).

The log also has an entry for every photo the brain asked for (`take_photo`) and every one it received (`photo`: file, camera, resolution, time, and in `markers` the four points of every marker that the phone saw), so a missing photo is visible.

Game state can be restored from `events.jsonl` alone. The `data/` directory is outside the container (a volume) and in `.gitignore`. A game recorded at a friend's place can be moved home by copying its folder.

## Steps

**Step 1, a game on any set of devices.** Details in `docs/STEP-1.md`.

**Step 2, the shelf.** A start screen with the whole collection.

- Statuses: owned, in progress, solved, given away.
- Scanning a barcode with the phone adds a puzzle to the shelf. Search order: our own shelf, then UPCitemdb, and finally a photo of the box and the number of pieces entered by hand. Jigsaw-Wiki has barcodes too, but its search does not find them.
- After scanning, the user sees right away whether we already have the puzzle and whether it has been solved.
- A puzzle can be added as solved earlier, without any game. The box is enough, and the date is optional.
- Puzzle card: a photo of the box and of the finished puzzle, dates and times of games, missing pieces, a note. After step 3, also the hardest spots and the animation.
- There is no complete public barcode database for jigsaw puzzles, so filling in details by hand must be quick and needed only once.
- Not every browser has a built-in barcode reader, so the app has its own: a library in `app/web/barcode-detector/`.

**Step 3, analysis.** A separate process run after the game. Details in `docs/STEP-3.md`. It comes before voice, because the data of a game cannot be recorded again.

- Four markers at the corners of the mat make it possible to convert each photo to a top view, even from a camera standing to the side. They are Micro QR codes, ready to print in `docs/markers.pdf`: the numbers 73501 to 73504 clockwise from the top left corner of the picture, 44 mm wide without the white margin.
- We divide the photo of the box or of the finished puzzle into a grid with roughly as many cells as there are pieces.
- We analyse the photos from the end. For each cell we look for the first photo from which it already looks like the finished picture.
- Each cell gets a time and a confidence rating: "visible" or "inferred, between photos A and B".
- With several cameras, for each cell we choose the shot in which it is visible.
- Result: a map of the order, a map of area difficulty, a time-lapse animation.
- We calculate difficulty for areas, not single pieces, because several people work at the same time. The calculation must account for the end of the game going faster, because few pieces are left.

**Step 4, voice mode.** As described in "Voice mode". One phone on a tripod then gives full data.

**Step 5, convenience.** A live progress map on the display, a comparison of successive games with the same puzzle.

**Later.** A physical Bluetooth button is just another source of `click`.

## Known pitfalls

- With the user's own domain, the router may block a public name that points to a local address. A local DNS entry helps.
- A phone starts playing sound only after the screen is touched, so voice mode is turned on with a button.
- A command word must be a real word that is rarely used at the table. "Pasuje" (it fits) is out, because people also say "nie pasuje" (it doesn't fit).
- A muted iPhone may not play sounds from the page. To be checked on a device.
- Guest Wi-Fi often blocks connections between devices.
- A phone used as a camera must be connected to a charger, and the page must stay on the screen.
- On Android we still need to check that the camera works when the app is opened from the home screen icon. On an iPhone it does.
- Touching a phone that is a camera may shift the frame. The markers will correct this, because each photo is converted separately.
- Islands assembled to the side and moved later, and loose pieces sorted by colour, will confuse the analysis. Uniform areas, e.g. sky, will give the least certain result.

## Numbers from the first game

They come from a simple timer without a camera. They are suitable as a test scenario.

- 194 pieces in 38 minutes, 4 people, 11.9 s per piece on average
- every third click came less than 5 s after the previous one, and the shortest interval was 0.4 s
- breaks longer than 20 s made up half of the game time; idle photos would have added 43 images
- a large game is over 1200 photos, which at about 4 MB each gives nearly 5 GB

## Decisions

| Topic | Decision |
|---|---|
| Name | Puzlaro, Esperanto for "a collection of puzzles" |
| Licence | MIT |
| Stack | Python with FastAPI, pages in plain HTML, CSS and JS with no build step. Analysis and voice will also be in Python |
| Proxmox VE | our own small script and a native installation. The shared engine of community-scripts would bring telemetry and an app that runs as root, and Docker in the container would be one more layer to maintain |
| Certificate on an iPhone | accepting the warning is enough, installing is optional |
| Inactivity | the 30 minutes before a game closes automatically do not count towards the timer |

**Open:** whether the four probes pass on Android, in the browser and from the home screen icon. Nobody has checked this yet.
