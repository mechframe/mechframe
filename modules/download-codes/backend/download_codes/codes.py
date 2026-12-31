"""A code: made, read as people type it, and looked up by its hash.

Twelve characters from 28: no vowels, so a code never spells a word, and none of `0 O 1 I L`,
so none is taken for another on a small card. That's 28^12, about 2 x 10^17: nobody finds one
by trying, and a table of hashes, were it ever read, isn't worth trying either.
"""

from __future__ import annotations

import hashlib
import re
import secrets
from typing import Final

ALPHABET: Final = "23456789BCDFGHJKMNPQRSTVWXYZ"
LENGTH: Final = 12
_GROUP: Final = 4
_BETWEEN = re.compile(r"[\s\-\u2013\u2014_.]+")
_WHOLE = re.compile(f"[{ALPHABET}]{{{LENGTH}}}")


def make() -> str:
    """A new one, as it's printed: `K7TM-2XWP-9BHQ`."""
    return shown("".join(secrets.choice(ALPHABET) for _ in range(LENGTH)))


def shown(letters: str) -> str:
    return "-".join(letters[at : at + _GROUP] for at in range(0, len(letters), _GROUP))


def read(typed: str) -> str | None:
    """What somebody typed as it's printed, whatever they put between the letters and
    whichever case, or None for what can't be a code."""
    letters = _BETWEEN.sub("", typed).upper()
    return shown(letters) if _WHOLE.fullmatch(letters) else None


def digest(value: str) -> str:
    """The hash a code, or a browser's key, is kept and looked up by."""
    return hashlib.sha256(f"download-codes:{value}".encode()).hexdigest()


def new_key() -> str:
    """What a browser keeps, to come back to its place in a code everyone shares."""
    return secrets.token_urlsafe(24)
