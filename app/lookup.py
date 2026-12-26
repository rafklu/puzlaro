"""Asks a public database about the barcode of a box.

The phone would do it by itself, but the database lets only its own page read the answers. So this
only passes the question and the answer on, and the phone decides what they mean (app/web/barcode.js).
"""

import asyncio
import json
import logging
import urllib.error
import urllib.request
from collections import OrderedDict

from fastapi import APIRouter, HTTPException, Response

from app.shelf import checked

log = logging.getLogger("puzlaro")

# Free and without an account: 100 questions a day and 6 a minute from one home.
DATABASE = "https://api.upcitemdb.com/prod/trial/lookup?upc="
TIMEOUT = 10
LARGEST_ANSWER = 1024 * 1024
REMEMBERED = 200


class LimitReached(Exception):
    """The database answers no more questions for some time."""


def ask(code: str) -> bytes:
    """The answer of the database. Raises LimitReached or OSError."""
    request = urllib.request.Request(DATABASE + code, headers={"User-Agent": "Puzlaro"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            answer = response.read(LARGEST_ANSWER + 1)
    except urllib.error.HTTPError as error:
        if error.code == 429:
            raise LimitReached from None
        raise
    if len(answer) > LARGEST_ANSWER:
        raise OSError("the answer is too long")
    return answer


def create_router(allowed: bool) -> APIRouter:
    router = APIRouter()
    # Showing the same box again does not use up the limit.
    answers: OrderedDict[str, bytes] = OrderedDict()

    @router.get("/barcodes/{code}")
    async def look_up(code: str) -> Response:
        try:
            code = checked({"ean": code})["ean"]
        except ValueError:
            code = None
        if not allowed or code is None:
            raise HTTPException(404)
        if code not in answers:
            try:
                answer = await asyncio.to_thread(ask, code)
                json.loads(answer)
            except LimitReached:
                raise HTTPException(429) from None
            except (OSError, ValueError) as error:
                log.warning("No answer about a barcode: %s", type(error).__name__)
                raise HTTPException(502) from None
            answers[code] = answer
            if len(answers) > REMEMBERED:
                answers.popitem(last=False)
        return Response(answers[code], media_type="application/json", headers={"Cache-Control": "no-store"})

    return router
