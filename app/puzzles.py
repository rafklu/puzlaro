"""The shelf: puzzles kept on disk, together with the games in which we solved them."""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Request, Response
from fastapi.responses import FileResponse

from app.brain import Brain
from app.requests import ID_PATTERN, small_json, uploaded_jpeg
from app.shelf import checked, in_order, progress
from app.storage import PuzzleFolder

MAX_BOX = 10 * 1024 * 1024  # the phone makes it smaller, usually below 0.5 MB
EMPTY = {
    "name": "", "size": None, "missing": None, "note": "", "ean": None, "given": False, "solved_at": None,
}  # fmt: skip
NO_STORE = {"Cache-Control": "no-store"}
# The address of a photo changes with every new version.
FOREVER = {"Cache-Control": "private, max-age=31536000, immutable"}

PuzzleId = Annotated[str, Path(pattern=ID_PATTERN)]


class Puzzles:
    def __init__(self, brain: Brain, clock: Callable[[], int]):
        self.brain = brain
        self.clock = clock
        brain.to_continue = self.unfinished
        self._details: dict[str, dict] = {}
        for folder in brain.storage.all_puzzles():
            if (details := folder.read()) is not None:
                self._details[folder.id] = self._known(details)

    @staticmethod
    def _known(details: dict) -> dict:
        """Fields that somebody broke by hand are left out, not the whole puzzle."""
        known = dict(EMPTY)
        for name in EMPTY:
            try:
                known |= checked({name: details[name]})
            except (KeyError, ValueError):
                continue
        added = details.get("added_at")
        return known | {"added_at": added if isinstance(added, int) else 0}

    def describe(self, puzzle_id: str | None) -> dict | None:
        details = self._details.get(puzzle_id)
        if details is None:
            return None
        return {
            "id": puzzle_id,
            "name": details["name"],
            "size": details["size"],
            "box": self._folder(puzzle_id).box_version,
            "placed": self._progress(puzzle_id)["placed"],
        }

    def unfinished(self) -> str | None:
        """The puzzle that waits on the table: it was in the last game and is not finished."""
        last = self.brain.current
        if last is None or last.discarded or last.game.status == "open":
            return None
        details = self._details.get(last.puzzle)
        if details is None or details["given"] or self._progress(last.puzzle)["state"] != "now":
            return None
        return last.puzzle

    def _progress(self, puzzle_id: str) -> dict:
        details = self._details[puzzle_id]
        games = self.brain.sessions(self.clock()).get(puzzle_id, [])
        return progress(details["size"], details["solved_at"], games)

    def shelf(self) -> list[dict]:
        sessions = self.brain.sessions(self.clock())
        puzzles = []
        for id, details in self._details.items():
            games = sorted(sessions.get(id, []), key=lambda game: -game.started_at)
            puzzles.append(
                {
                    "id": id,
                    **details,
                    **progress(details["size"], details["solved_at"], games),
                    "box": self._folder(id).box_version,
                    "used_at": max([details["added_at"], *(game.started_at for game in games)]),
                    "games": [vars(game) for game in games],
                }
            )
        return in_order(puzzles)

    def save(self, puzzle_id: str, given: dict) -> None:
        """Add a puzzle or change the given details. Doing it again changes nothing."""
        before = self._details.get(puzzle_id) or {**EMPTY, "added_at": self.clock()}
        details = before | checked(given)
        self._folder(puzzle_id).write(details)
        self._details[puzzle_id] = details

    def reset(self, puzzle_id: str) -> bool:
        """Count from zero: only the attempt in progress, otherwise the whole history. Returns
        False when a game with this puzzle is on."""
        details = self._details[puzzle_id]
        games = self.brain.sessions(self.clock()).get(puzzle_id, [])
        if any(game.status == "open" for game in games):
            return False
        found = progress(details["size"], details["solved_at"], games)
        whole = found["state"] != "now"
        for game in [game.game for game in games] if whole else found["attempt"]:
            self.brain.discard(game, self.clock())
        if whole:
            self.save(puzzle_id, {"solved_at": None})
        return True

    def remove(self, puzzle_id: str) -> None:
        if self._details.pop(puzzle_id, None) is not None:
            self.brain.storage.remove_puzzle(self._folder(puzzle_id))
        if self.brain.next_puzzle == puzzle_id:
            self.brain.next_puzzle = None

    def _folder(self, puzzle_id: str) -> PuzzleFolder:
        return self.brain.storage.puzzle(puzzle_id)

    def _choice(self, message: dict) -> str | None:
        puzzle = message.get("puzzle")
        if puzzle is not None and puzzle not in self._details:
            raise HTTPException(404)
        return puzzle

    def create_router(self, changed: Callable[[], None]) -> APIRouter:
        """`changed()` is called when the screens of the game may show something else."""
        router = APIRouter()

        @router.get("/shelf")
        async def shelf(response: Response) -> dict:
            response.headers.update(NO_STORE)
            return {"puzzles": self.shelf()}

        @router.put("/puzzles/{puzzle}", status_code=204)
        async def save(puzzle: PuzzleId, request: Request) -> None:
            try:
                self.save(puzzle, await small_json(request))
            except ValueError:
                raise HTTPException(422) from None
            changed()

        @router.delete("/puzzles/{puzzle}", status_code=204)
        async def remove(puzzle: PuzzleId) -> None:
            self.remove(puzzle)
            changed()

        @router.post("/puzzles/{puzzle}/reset", status_code=204)
        async def reset(puzzle: PuzzleId) -> None:
            if puzzle not in self._details:
                raise HTTPException(404)
            if not self.reset(puzzle):
                raise HTTPException(409)
            changed()

        @router.post("/puzzles/{puzzle}/box", status_code=204)
        async def upload_box(puzzle: PuzzleId, request: Request) -> None:
            if puzzle not in self._details:
                raise HTTPException(404)
            folder = self._folder(puzzle)
            async with uploaded_jpeg(request, folder.path, MAX_BOX) as (upload, _):
                upload.replace(folder.box)
            changed()

        @router.get("/puzzles/{puzzle}/box.jpg")
        async def box(puzzle: PuzzleId) -> FileResponse:
            folder = self._folder(puzzle)
            if puzzle not in self._details or folder.box_version is None:
                raise HTTPException(404)
            return FileResponse(folder.box, media_type="image/jpeg", headers=FOREVER)

        @router.put("/next-puzzle", status_code=204)
        async def choose(request: Request) -> None:
            """The puzzle for the game that somebody will start next."""
            self.brain.next_puzzle = self._choice(await small_json(request))
            changed()

        @router.put("/games/{game}/puzzle", status_code=204)
        async def assign(game: str, request: Request) -> None:
            message = await small_json(request)
            puzzle = self._choice(message)
            id, device = (str(message.get(name, "")) for name in ("id", "device"))
            if len(id) < 8 or not self.brain.assign(game, puzzle, id[:64], device[:64], self.clock()):
                raise HTTPException(404)
            changed()

        return router
