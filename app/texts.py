"""Interface texts used on the server side. The browser reads the same file."""

import json
from functools import cache
from pathlib import Path

WEB = Path(__file__).parent / "web"


@cache
def _texts() -> dict[str, str]:
    return json.loads((WEB / "i18n" / "pl.json").read_text(encoding="utf-8"))


def text(key: str, **values: str) -> str:
    result = _texts()[key]
    for name, value in values.items():
        result = result.replace("{" + name + "}", value)
    return result
