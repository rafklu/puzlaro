# Step 2: the shelf

**Goal:** see which puzzles we have, which are solved, and know what every game was about.

**In scope:** the collection as a jigsaw of box photos, adding a puzzle with a photo and the number of pieces, a card with details and past games, choosing the puzzle before or after a game, correcting the details.

**Out of scope:** voice, analysis, a map of the hardest areas.

Nothing here may add a step before the first click. Whoever does not care about the shelf plays exactly as in step 1.

## Stages

### A. Shelf in the brain

- `app/shelf.py`: when a puzzle is in progress, solved or not started, from its games. Knows nothing about files, the network or the clock.
- Puzzles on disk, the endpoints, and the puzzle of a game written in its event log.

### B. Screens

- The collection, the card, the details.
- Adding: a photo of the box, then the number of pieces. Two taps for 500, 1000 and 1500 pieces.
- "Wybierz do gry" on the card chooses the puzzle for the next game. "Które to puzzle?" after a game says what it was. An unfinished puzzle is chosen by itself.
- A page with a form: name, number of pieces, missing pieces, the barcode, a note, solved earlier, given away.
- "Sfotografuj puzzle": after a game, from any device, and later on the card of the puzzle.
- "Wyzeruj wynik": counting from zero after a game started by mistake.

### C. Barcodes

- The same screen as the photo of the box reads the code by itself. Search order: our own shelf, then UPCitemdb. Needs a library, because not every browser has a reader.
- Reading, understanding the answer and downloading the picture happen on the phone. The server only passes the question on (`app/lookup.py`).

## Acceptance criteria

1. A puzzle of 1000 pieces is added with two taps after opening the camera: the photo and the number.
2. The collection shows at a glance what is in progress, not solved and solved, also to someone who does not tell the colours apart.
3. A game started from the card of a puzzle belongs to it. A game started without a puzzle can get one after its end.
4. A puzzle solved over several evenings shows how much is done, and becomes solved by itself at the end.
5. Restarting the container loses nothing. Deleting a puzzle leaves its games and photos.
6. Without a connection the shelf says so and nothing entered is lost.
7. Everything looks the same on a phone and on a laptop, only bigger, and all texts have enough contrast.
