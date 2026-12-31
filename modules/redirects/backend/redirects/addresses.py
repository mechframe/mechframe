"""How an old address is read, matched and followed (contract §3), with no database:
what's written becomes a key, a key finds its redirect, and a set of them is walked
to see that none goes round in circles."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Iterator
from typing import Final, Protocol
from urllib.parse import quote, unquote, urlsplit

from kernel import server_copy
from redirects.models import MAX_PATH, MAX_TO

#: The site's own, which never lead elsewhere.
_OWN: Final = ("/api", "/admin")
#: The moves a browser follows before it gives up.
MOST_MOVES: Final = 20
#: A step no address has, for one that stands for all that's under an old address.
_ANY: Final = "\0"
#: What only something looking for a way in asks for, and what may name a person.
_NOBODYS: Final = re.compile(r"/\.|@|^/(?:wp-admin|wp-login\.php|xmlrpc\.php)(?:/|$)")


class Rule(Protocol):
    """A redirect's parts, as the table and a line being read both have them."""

    key: str
    under: bool
    rest: bool
    to: str


class Refused(ValueError):
    """Why an address can't be used, in the words staff read, and which `field`."""

    def __init__(self, field: str, why: str) -> None:
        super().__init__(why)
        self.field, self.why = field, why


def _steps(path: str) -> list[str]:
    return [step for step in path.split("/") if step]


def key(path: str) -> str:
    """A decoded path as it's matched: capitals, a last slash and a doubled one
    make no difference."""
    return "/" + "/".join(_steps(unicodedata.normalize("NFC", path).casefold()))


def countable(path: str) -> str | None:
    """The key an address nobody answers is counted under, or None for one that
    isn't worth a line: too long, a scanner's, or one that may name a person."""
    found = key(path)
    if len(found) > MAX_PATH or found == "/" or _control(found) or _NOBODYS.search(found):
        return None
    return found


def _dots(path: str) -> bool:
    """Whether a decoded path has a step a browser takes out before it asks: it
    would be followed, and walked for circles, as an address it isn't."""
    return any(step in (".", "..") for step in _steps(path))


#: Said of one, at either end.
_NO_DOTS: Final = "Write it without /./ or /../ in it, as a browser asks for it."


def _control(text: str) -> bool:
    return any(unicodedata.category(letter) in ("Cc", "Cs") for letter in text)


def old(written: str) -> str:
    """An old address as it's kept: a path, decoded, from a path or a whole address
    of any site, since the old site had its own name. `Refused` for what can't be one."""
    written = written.strip()
    if not written:
        raise Refused("old", "Write the old address.")
    whole = re.match(r"https?://", written, re.I) is not None
    if not whole and (not written.startswith("/") or written.startswith("//")):
        raise Refused("old", "Start it with /, or paste the whole address.")
    try:
        parts = urlsplit(written if whole else f"https://old.example{written}")
    except ValueError:
        raise Refused("old", "That isn't an address.") from None
    path = "/" + "/".join(_steps(unquote(parts.path)))
    if "*" in path:
        raise Refused("old", "Leave the * out, and switch on “Everything under it too”.")
    if path == "/":
        if parts.query:
            raise Refused(
                "old", "It's only told apart by what's after the ?, and that can't be sent on."
            )
        raise Refused("old", "That's the home page, which every site has.")
    if any(key(path) == own or key(path).startswith(f"{own}/") for own in _OWN):
        raise Refused("old", "The site keeps /api and /admin for itself.")
    if len(path) > MAX_PATH or len(key(path)) > MAX_PATH:
        raise Refused("old", f"It's longer than {MAX_PATH} letters.")
    if _control(path):
        raise Refused("old", "It holds a letter no address can.")
    if _dots(path):
        raise Refused("old", _NO_DOTS)
    return path


def goes_to(written: str) -> str:
    """Where a redirect goes, as it's kept: a path on this site, or another site's
    whole https address. A whole address of this site's is its path."""
    written = written.strip()
    if not written:
        raise Refused("to", "Write where it goes.")
    if len(written) > MAX_TO:
        raise Refused("to", f"It's longer than {MAX_TO:,} letters.")
    own = server_copy.own_path(written)
    found = quote(own if own is not None else written, safe="/:?#[]@!$&'()*+,;=%~")
    try:
        if found.startswith("/"):
            server_copy.Moved(found)
        else:
            server_copy.Moved(found, away=True)
    except ValueError:
        if found.lower().startswith("http://"):
            why = "Start another site's address with https://."
        else:
            why = "Start it with / for a page here, or with https:// for another site."
        raise Refused("to", why) from None
    if not away(found) and _dots(path_of(found)):
        raise Refused("to", _NO_DOTS)
    return found


def away(to: str) -> bool:
    return not to.startswith("/")


def path_of(to: str) -> str:
    """The page a redirect on this site goes to, decoded, with no query."""
    return unquote(re.split(r"[?#]", to, maxsplit=1)[0]) or "/"


def takes(asked: str) -> list[str]:
    """The keys that could take an address, itself first, then each it's under. None
    is longer than a key may be, so a made-up address of any length costs little."""
    found: list[str] = []
    so_far = ""
    for step in _steps(asked):
        so_far = f"{so_far}/{step}"
        if len(so_far) > MAX_PATH:
            break
        found.append(so_far)
    return found[::-1]


def best[Found: Rule](asked: str, among: Iterable[Found]) -> Found | None:
    """Of the redirects at `takes(asked)`, the one that takes it: its own, else the
    longest it's under."""
    found = [each for each in among if each.key == asked or each.under]
    return max(found, key=lambda each: len(each.key), default=None)


def where(rule: Rule, asked: str) -> str | None:
    """Where `rule` sends `asked`, a decoded path. None when that's where it is
    already, or when the rest of it climbs out of its folder."""
    to = rule.to
    if rule.under and rule.rest:
        left = _steps(asked)[len(_steps(rule.key)) :]
        if any(step in (".", "..") for step in left):
            return None
        found = re.match(r"([^?#]*)(.*)", to, re.S)
        if found is not None and left:  # every address matches: mypy can't know
            to = f"{found[1].rstrip('/')}/{quote('/'.join(left), safe='/')}{found[2]}"
    if not away(to) and key(path_of(to)) == key(asked):
        return None
    return to


class Book:
    """Every redirect at once, to see that a new one leads somewhere in the end."""

    def __init__(self, rules: Iterable[Rule]) -> None:
        self._rules = {rule.key: rule for rule in rules}

    def __contains__(self, key: object) -> bool:
        return key in self._rules

    def __len__(self) -> int:
        return len(self._rules)

    def put(self, rule: Rule) -> None:
        self._rules[rule.key] = rule

    def drop(self, key: str) -> None:
        self._rules.pop(key, None)

    def _walk(self, asked: str) -> Iterator[str]:
        while True:
            some = (self._rules[one] for one in takes(asked) if one in self._rules)
            rule = best(asked, some)
            to = where(rule, asked) if rule else None
            if to is None or away(to):
                return
            asked = key(path_of(to))
            yield asked

    def _circles(self, start: str) -> bool:
        seen = {start}
        for moves, at in enumerate(self._walk(start), start=1):
            if at in seen or moves >= MOST_MOVES:
                return True
            seen.add(at)
        return False

    def goes_round(self, rule: Rule | None = None) -> str | None:
        """The key of a redirect that never ends, or None. Any circle `rule` makes
        goes through it, so it's walked alone, unless what's under it goes along
        with the rest of its address: then, or with no `rule`, they all are."""
        some = [rule] if rule and not (rule.under and rule.rest) else self._rules.values()
        for each in some:
            start = f"{each.key}/{_ANY}" if each.under and each.rest else each.key
            if self._circles(start):
                return each.key
        return None
