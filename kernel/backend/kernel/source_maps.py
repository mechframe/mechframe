"""The web app the site serves, and where a place in its built files is in the
source they were made from (decision 0166; `kernel.page_errors` asks).

A browser says an error is at `/assets/index-CsO2uJtx.js:1:48213`, which helps
nobody. The build's source maps (Vite's `build.sourcemap: "hidden"`, which a new
site's `web/vite.config.ts` sets) say it's `src/modules/shop/Cart.tsx`, line 88, and
what that line says. They're read here alone: an address that ends in `.map` is a
404 (`server_copy.app_file`), so nobody is sent a site's source.

Without a map, or with one that can't be read, a place is the built file's own.
Maps are of version 3, as the specification (ECMA-426) has it; an index map, which
Vite doesn't make, isn't read.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from array import array
from bisect import bisect_right
from collections import OrderedDict
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final
from urllib.parse import unquote, urlsplit

log = logging.getLogger(__name__)

#: A map bigger than this isn't read: a site's are a megabyte or two.
MAX_MAP: Final = 48 * 1024 * 1024
#: The maps kept ready at once.
KEPT: Final = 6
#: The most that's kept of a line of code.
MAX_CODE: Final = 200

_SCRIPT = re.compile(r"<script\b[^>]*>", re.I)
_MODULE = re.compile(r"""\btype\s*=\s*["']?module\b""", re.I)
_SRC = re.compile(r"""\bsrc\s*=\s*["']([^"']+)["']""", re.I)
_ASSET = re.compile(r"/assets/([A-Za-z0-9_.~-]+\.m?js)")
_UP = re.compile(r"^(?:\.{1,2}/)+")
_DIGITS = {
    char: value
    for value, char in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/")
}


@dataclass(frozen=True)
class Spot:
    """A place as the browser gives it: a built file, and its line and column from 1."""

    asset: str
    line: int
    column: int


@dataclass(frozen=True)
class Place:
    """A place in the source; in the built file when the build has no map for it."""

    #: "src/modules/shop/Cart.tsx", or "assets/index-CsO2uJtx.js".
    file: str
    line: int
    column: int
    #: The line's own words; "" when they aren't known.
    code: str = ""
    #: It's the site's, MechFrame's or a module's, not a library's.
    own: bool = True
    #: Found by a map: `file` is a source.
    mapped: bool = False


def asset(address: str) -> str | None:
    """The built script an address names, whatever its host: `index-CsO2uJtx.js`."""
    try:
        parts = urlsplit(address)
    except ValueError:
        return None
    if parts.scheme not in ("http", "https", ""):
        return None
    found = _ASSET.fullmatch(unquote(parts.path))
    return found.group(1) if found else None


def _numbers(segment: str) -> list[int]:
    """A segment's numbers, from Base64 VLQ. KeyError for what isn't."""
    found = []
    value = shift = 0
    for char in segment:
        digit = _DIGITS[char]
        value |= (digit & 31) << shift
        if digit & 32:
            shift += 5
            continue
        found.append(-(value >> 1) if value & 1 else value >> 1)
        value = shift = 0
    return found


class _Map:
    """One map, read whole. Raises ValueError, KeyError or TypeError for a bad one."""

    def __init__(self, data: Any) -> None:
        if not isinstance(data, dict) or data.get("version") != 3 or "sections" in data:
            raise ValueError("it isn't a source map of version 3")
        root = data.get("sourceRoot") or ""
        sources = [f"{root}{each or ''}" for each in data["sources"]]
        ignored = {int(each) for each in data.get("ignoreList") or ()}
        self.files = [_UP.sub("", each) for each in sources]
        self.own = [
            index not in ignored and "node_modules/" not in name and "\0" not in name
            for index, name in enumerate(self.files)
        ]
        given = data.get("sourcesContent") or []
        #: The sources' own text, but for the libraries', which is most of it.
        self._text = [
            text if own and isinstance(text, str) else None
            for own, text in zip(self.own, [*given, *[None] * len(sources)], strict=False)
        ]
        self._lines = self._decoded(data["mappings"])

    @staticmethod
    def _decoded(mappings: str) -> list[tuple[array[int], array[int], array[int], array[int]]]:
        """Each built line's columns, in order, and the source, line and column of each."""
        source = row = column = 0
        lines = []
        for line in mappings.split(";"):
            at = 0
            columns, files, rows, places = array("i"), array("i"), array("i"), array("i")
            for segment in line.split(","):
                if not segment:
                    continue
                numbers = _numbers(segment)
                at += numbers[0]
                columns.append(at)
                if len(numbers) >= 4:
                    source += numbers[1]
                    row += numbers[2]
                    column += numbers[3]
                files.append(source if len(numbers) >= 4 else -1)
                rows.append(row)
                places.append(column)
            lines.append((columns, files, rows, places))
        return lines

    def place(self, line: int, column: int) -> Place | None:
        """The source of a built line and column, both from 1; None where there's none."""
        if not 1 <= line <= len(self._lines):
            return None
        columns, files, rows, places = self._lines[line - 1]
        index = bisect_right(columns, column - 1) - 1
        if index < 0 or not 0 <= files[index] < len(self.files):
            return None
        source = files[index]
        return Place(
            file=self.files[source],
            line=rows[index] + 1,
            column=places[index] + 1,
            code=self._code(source, rows[index]),
            own=self.own[source],
            mapped=True,
        )

    def _code(self, source: int, row: int) -> str:
        text = self._text[source] if source < len(self._text) else None
        lines = text.split("\n") if text else []
        return lines[row].strip()[:MAX_CODE] if row < len(lines) else ""


@dataclass
class WebBuild:
    """The build this process serves (`app.state.page_errors.build`)."""

    #: WEB_DIST, resolved; None when it's unset.
    root: Path | None = None
    #: Its entry script, which a browser names as the build it runs: a new build's is
    #: another. "" when there's none, and then nothing is heard of.
    name: str = ""
    _maps: OrderedDict[str, _Map | None] = field(default_factory=OrderedDict)
    _one: asyncio.Lock = field(default_factory=asyncio.Lock)

    @classmethod
    def of(cls, root: Path | None, text: str) -> WebBuild:
        """The build whose index.html says `text`."""
        for tag in _SCRIPT.findall(text) if root is not None else ():
            address = _SRC.search(tag) if _MODULE.search(tag) else None
            name = asset(address.group(1)) if address else None
            if name:
                return cls(root, name)
        return cls(root)

    def has(self, name: str) -> bool:
        """Whether `name` is one of the build's scripts."""
        return self.root is not None and (self.root / "assets" / name).is_file()

    async def places(self, spots: Sequence[Spot]) -> list[Place]:
        """Where each is in the source, or in the built file when nothing says."""
        found = []
        for spot in spots:
            map_ = await self._map(spot.asset)
            place = map_.place(spot.line, spot.column) if map_ else None
            found.append(place or Place(f"assets/{spot.asset}", spot.line, spot.column))
        return found

    async def _map(self, name: str) -> _Map | None:
        """A script's map, read once, off the event loop, one at a time."""
        async with self._one:
            if name not in self._maps:
                self._maps[name] = await asyncio.to_thread(self._read, name)
                while len(self._maps) > KEPT:
                    self._maps.popitem(last=False)
            self._maps.move_to_end(name)
            return self._maps[name]

    def _read(self, name: str) -> _Map | None:
        if self.root is None:
            return None
        path = self.root / "assets" / f"{name}.map"
        try:
            if path.stat().st_size > MAX_MAP:
                raise ValueError("it's too big")
            return _Map(json.loads(path.read_text("utf-8")))
        except FileNotFoundError:
            return None  # a build without maps: nothing's wrong
        except (OSError, ValueError, KeyError, TypeError, IndexError, OverflowError) as error:
            log.warning("The source map of %s couldn't be read (%s).", name, type(error).__name__)
            return None
