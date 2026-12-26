# Step 3: the analysis

**Goal:** after a game, see how the picture grew: an animation, the order in which the areas were filled, and which of them were the hardest.

**In scope:** complete data from every game, straightened photos, the animation, the map of the order, the map of difficulty, all of it on the card of the puzzle.

**Out of scope:** voice (step 4), a live map during a game (step 5), finding out who placed which piece.

Nothing here may add a step before the first click. A game without a camera or without markers works as before, only without the analysis.

## What we have and what is missing

Checked on 26 December 2026 in the code and in the games recorded so far. None of them shows a real puzzle yet.

| Data | Today | Missing |
|---|---|---|
| when each piece was placed | yes, with corrections and pauses | nothing |
| a photo after each piece | yes, 1.5 s after the click, and every 20 s of silence | the last one was missing after a quick "Pauza", stage A adds it |
| a photo of the empty mat | yes, the first one after the start | a check that nothing covers it |
| the finished picture | "Sfotografuj puzzle", from any phone | nothing |
| the corners of the mat | markers to print | the camera did not say whether it saw them, stage A adds it |
| the number of pieces | on the shelf, or the count | rows and columns, estimated from the shape of the picture |
| space on the disk | stage A adds a warning before a game that may not fit | nothing |

A photo takes about 0.7 MB from a laptop (2560 x 1472) and more from an iPhone (3024 x 4032). A game of 1000 pieces is over 1000 photos, so 1 to 3 GB from one camera.

## Markers

The first version of `docs/markers.pdf` had ArUco markers. They would need another library, both on the phone and on the server. The reader of barcodes that we already have finds Micro QR codes together with their corners, so the phone can check the mat before the start and the analysis can use the same code.

Tried in a simulation: a mat of 100 x 70 cm in perspective, a picture of 2560 x 1472, all four codes read or not.

| Code | Camera tilted by 35 degrees | by 45 degrees | by 45 degrees, blurred more |
|---|---|---|---|
| QR 45 mm, 130 cm of the table in the picture | 1 of 4 | not tried | not tried |
| Micro QR 45 mm, 130 cm | 4 of 4 | not tried | not tried |
| Micro QR 60 mm, 130 cm | 4 of 4 | 4 of 4 | 2 of 4, 4 of 4 in a smaller picture |
| Micro QR 60 mm, 180 cm | 4 of 4 | 4 of 4 | 1 of 4 |

So: Micro QR, 60 mm, one number in each corner, read at two sizes of the picture. A wrong number appeared once, so only our four numbers count, and only when they lie in the right order. **Not tried on a real table yet.**

## Stages

### A. Complete data (built, not tried on a real table)

It comes first, because a game cannot be recorded again.

- New markers to print: four Micro QR codes on one A4 page, with a line that says which corner is which. The old file goes away.
- The camera before the start says how many markers it sees, for example "Widzę 3 z 4 znaczników". It is a small line in the middle, not a condition: "Zaczynamy" works anyway.
- During a game the markers are read in every photo on the phone, and their positions go to the log with the photo. The analysis then does not have to look for them again.
- A photo at the start and at every pause. A game ends from a pause, so this is also the photo of the last piece.
- A warning when there is less space on the disk than a game of this size may need.
- `python -m app.report` says from the log whether a game is good enough: photos asked for and received, photos with all four markers, the longest gap. Nothing about it is written down, because it all comes from the log.

**Done when:** a short game of 20 pieces on a real table gives a photo for every piece, and at least 9 out of 10 have four markers.

### B. The first real game

Then `python -m app.report` tells whether to go on. A small puzzle of 100 to 300 pieces, one evening, from an empty mat to the last piece. A tripod or a shelf above the table, a charger, steady light. It checks everything that a simulation cannot: hands, reflections, evening light, a moved phone.

### C. Straightened photos and the animation

- Every photo is turned into a view from above with the four markers. A photo without them uses the nearest one, when the camera has not moved.
- The colours are evened out with the white around the markers, because the light changes in the evening.
- The rectangle of the puzzle is where the last photo differs from the empty mat.
- The animation is a series of small pictures that the browser plays, one for every few pieces.

### D. The maps

- The picture is divided into a grid, about as many cells as pieces.
- For each cell we go back from the last photo and look for the first one from which it already looks finished. A hand covers a cell only for a moment, so one different photo in between does not matter.
- Each cell gets a time and a confidence: seen, or somewhere between two photos.
- Difficulty is counted for areas of about 20 pieces. It is the time spent on the pieces of an area, divided by the usual time at that moment of the game, because the last pieces always go faster.
- With several cameras each cell takes the one that sees it best.

### E. In the app

- The animation and the maps on the card of the puzzle. The names of the buttons are to be agreed with the user first.
- The analysis starts by itself after a game that has enough data, and never while somebody is playing.

## Where it runs

On the server, in Python, as a separate process that ends after the work, so a game never waits for it. It needs OpenCV and NumPy, about 75 MB to download. They become dependencies of the app only in stage C, after a trial shows that the results are worth it. Until then the trial runs on the computer of the author.

The container for Proxmox VE has 512 MB of memory. One photo from an iPhone takes about 37 MB when opened, so photos are read one at a time. To be measured in stage C.

## Risks

- **The first photos show loose pieces around the picture.** Only the rectangle of the puzzle counts, but pieces lying inside it look like placed ones until somebody moves them. Going back from the last photo solves this.
- **Islands put together at the side and moved later.** All their cells get the moment of the move. We show it as it is.
- **Uniform areas, such as sky.** A finished cell looks almost like the mat or its neighbour, so its confidence is low, and the map says so.
- **A puzzle solved over several evenings.** Each game starts with a picture that is partly done. Its first photo takes the place of the empty mat, and the mat should lie in the same place between the markers.
