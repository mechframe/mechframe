"""A site's guides, from Markdown files to what the page draws
(`dev plans/contracts/docs.md` §2).

`read` takes the folder and the menu once, as the site's options are made
(`docs.options.Docs`), and answers a `Book`: each guide as its answer, its
words for search, and the menu. It checks as it goes, and collects: a site is
told every fault at once, each by its file and line, in `ValueError`.

It runs in two passes. The first splits each file into its parts and learns
every address and every place in a page; the second makes the HTML, when a
link to another guide can be checked and written as its address. HTML is the
kernel's to make and to clean (`kernel.markdown`), so what a guide may say in
Markdown is what a page or a post may.

A guide is trusted code, like the rest of the site's: it's in Git and
reviewed. It's cleaned all the same, as every body the kernel draws.
"""

from __future__ import annotations

import hashlib
import html
import posixpath
import re
import unicodedata
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any, Literal, cast

import nh3

from docs.schemas import (
    DocsMenu,
    DocsMenuPage,
    DocsMenuSection,
    Guide,
    GuideChoice,
    GuideChoose,
    GuideCode,
    GuideHeading,
    GuideLink,
    GuideNote,
    GuidePicture,
    GuidePlace,
    GuideRow,
    GuideRows,
    GuideSay,
    GuideTab,
    GuideTabs,
    GuideWords,
    Tone,
)
from kernel import markdown

ROOT = "/docs"
INDEX = "index"
MAX_TITLE = 120
MAX_MENU = 60
MAX_BADGE = 40
MAX_SUMMARY = 300

#: A file's or a folder's name: lowercase letters and digits, single hyphens between them.
_NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
#: A name that answered once: another site's guides may have been spelled otherwise.
_OLD_NAME = re.compile(r"[A-Za-z0-9_~-][A-Za-z0-9._~-]*")
_KEY = re.compile(r"([a-z]+):(?:\s+(.*))?")
_FENCE = re.compile(r"(`{3,}|~{3,})[ \t]*([A-Za-z0-9_+#.-]*)[ \t]*")
_INDENTED_FENCE = re.compile(r"[ \t]+(?:`{3,}|~{3,})")
_BLOCK = re.compile(r":::[ \t]*([a-z]+)(?:[ \t]+(.*))?")
_PART = re.compile(r"==[ \t]+(.+)")
_HEADING = re.compile(r"(#{1,6})(?:[ \t]+(.*?))?(?:[ \t]+#+)?[ \t]*")
_OWN_ID = re.compile(r"(.*?)[ \t]*\{#([^}]*)\}")
_NUMBERED = re.compile(r"^\d+\.\s+")
#: A line that opens a comment, as Markdown has it: one among words is the words' own.
_COMMENT = re.compile(r" {0,3}<!--")
_PICTURE = re.compile(
    r"!\[(?P<alt>[^\]]*)\]\((?P<src>[^\s)]+)(?:[ \t]+\"(?P<caption>[^\"]*)\")?\)"
    r"(?:[ \t]+(?P<width>\d{1,5})x(?P<height>\d{1,5}))?[ \t]*"
)
#: `[words]: address`, `[^1]: a note` and `*[MCP]: …`: each needs the whole page, and a
#: guide's parts are drawn one by one.
_DEFINITION = re.compile(r" {0,3}\*?\[[^\]]+\]:")
_LINK = re.compile(r'(<a\b[^>]*?\bhref=")([^"]*)"')
_ANY_HEADING = re.compile(r"<h[1-6]>")
_ELSEWHERE = re.compile(r"(?:https?:|mailto:|tel:)", re.IGNORECASE)
#: Where one block ends and the next begins, so `_plain` puts a space there.
_EDGE = re.compile(
    r"<(?=/?(?:p|li|ul|ol|blockquote|pre|table|thead|tbody|tr|td|th|hr|br|figure|section)\b)"
)
_SPACES = re.compile(r"\s+")

#: Ids the page around a guide has: a heading can't be one of them.
_TAKEN = frozenset({"main", "root"})
_TONES = ("neutral", "success", "warning", "danger", "info")
_YES_NO = {"yes": True, "no": False}
_KEYS = ("title", "summary", "menu", "badge", "tone", "detail", "wide", "edit")
_BLOCKS = ("say", "note", "careful", "tabs", "choose", "rows")


# --- what the site's options give, and what they get --------------------------------------


@dataclass(frozen=True)
class MenuFolder:
    name: str
    pages: Sequence[str]


@dataclass(frozen=True)
class MenuPart:
    title: str
    pages: Sequence[str | MenuFolder]


@dataclass(frozen=True)
class Kept:
    """A guide as the site keeps it: its answer, its words for search, and a
    mark that changes when its file does."""

    guide: Guide
    words: str
    digest: str


@dataclass(frozen=True)
class Book:
    """A site's guides by address, in the menu's order."""

    guides: Mapping[str, Kept]
    menu: DocsMenu
    #: An old address, and the one that answers now.
    moved: Mapping[str, str]

    def find(self, path: str) -> Kept | None:
        """The guide at `path`, or the one it moved to: its `guide.path` says which."""
        return self.guides.get(self.moved.get(path, path))


EMPTY = Book(MappingProxyType({}), DocsMenu(sections=[]), MappingProxyType({}))


def path_of(name: str) -> str:
    """Where a guide answers: `install` at /docs/install, `modules/index` at /docs/modules."""
    folder, _, last = name.rpartition("/")
    if last == INDEX:
        return f"{ROOT}/{folder}" if folder else ROOT
    return f"{ROOT}/{name}"


# --- the first pass: a file's parts ---------------------------------------------------------


@dataclass
class _Words:
    lines: list[str]
    line: int


@dataclass
class _Block:
    """A `:::` block, its simple parts read; `titled` holds them by their `==` line."""

    kind: str
    label: str
    line: int
    lines: list[str]


#: What a file's body is, in order: words not yet made, a part already made, or a block.
_Piece = _Words | _Block | GuideCode | GuidePicture | GuideHeading


@dataclass
class _File:
    name: str
    text: str
    facts: dict[str, str] = field(default_factory=dict)
    pieces: list[_Piece] = field(default_factory=list)
    #: Each place in the page, and the line it's on.
    places: dict[str, int] = field(default_factory=dict)

    @property
    def file(self) -> str:
        return f"{self.name}.md"

    @property
    def path(self) -> str:
        return path_of(self.name)

    @property
    def title(self) -> str:
        return self.facts.get("title") or self.name

    @property
    def short(self) -> str:
        return self.facts.get("menu") or self.title


class _Faults(list[str]):
    def at(self, file: str, line: int, what: str) -> None:
        self.append(f"{file}:{line}: {what}")


def _inline(text: str) -> str:
    """One line's words without their marks: `The `add` command`. A line that opens as
    a list would, `1. Install it`, keeps its number, since it's read as a sentence is."""
    return markdown.plain(f"x {text}")[2:]


def _slug(title: str) -> str:
    """The address of a place in a page: `2. Add it to your AI tool` at `add-it-to-your-ai-tool`."""
    plain = unicodedata.normalize("NFKD", _NUMBERED.sub("", title, count=1))
    plain = plain.replace("'", "").replace(chr(0x2019), "")
    return "-".join(re.findall(r"[a-z0-9]+", plain.encode("ascii", "ignore").decode().lower()))


def _place(source: _File, text: str, line: int, faults: _Faults) -> tuple[str, str]:
    """A heading's words and its address, which nothing else in the page has."""
    own = _OWN_ID.fullmatch(text)
    title = _inline(own[1] if own else text)
    ident = own[2] if own else _slug(title)
    if not title:
        faults.at(source.file, line, "a heading has no words.")
    elif own and not _NAME.fullmatch(ident):
        faults.at(
            source.file,
            line,
            f"{{#{ident}}} isn't an address: lowercase letters, digits and single hyphens.",
        )
    elif not ident:
        faults.at(
            source.file,
            line,
            f'"{title}" makes no address of its own: give it one, "## {title} {{#its-name}}".',
        )
    elif ident in _TAKEN:
        faults.at(
            source.file,
            line,
            f'"#{ident}" is the page\'s own: give this heading another, "{{#its-name}}".',
        )
    elif ident in source.places:
        faults.at(
            source.file,
            line,
            f'"#{ident}" is on line {source.places[ident]} already: give this heading its own, '
            f'"{{#its-name}}".',
        )
    else:
        source.places[ident] = line
    return title, ident


def _facts(source: _File, lines: Sequence[str], faults: _Faults) -> int:
    """Reads the lines between the first two `---`; answers where the body starts."""
    if not lines or lines[0].rstrip() != "---":
        faults.at(
            source.file, 1, 'a guide opens with "---", its title and summary, and "---" again.'
        )
        return 0
    for index, raw in enumerate(lines[1:], start=1):
        line = raw.strip()
        if line == "---":
            break
        if not line:
            continue
        found = _KEY.fullmatch(line)
        if found is None or found[1] not in _KEYS:
            faults.at(source.file, index + 1, f'"{line}" isn\'t one of {", ".join(_KEYS)}.')
            continue
        key, value = found[1], (found[2] or "").strip()
        if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1].strip()
        if key in source.facts:
            faults.at(source.file, index + 1, f"{key} is said twice.")
        source.facts[key] = value
        _fact(source, key, value, index + 1, faults)
    else:
        faults.at(source.file, 1, 'the opening "---" is never closed by another.')
        return len(lines)
    for key in ("title", "summary"):
        if key not in source.facts:
            faults.at(source.file, 1, f"it has no {key}.")
    if "tone" in source.facts and "badge" not in source.facts:
        faults.at(source.file, 1, "tone colors a badge, and it has none.")
    return index + 1


def _fact(source: _File, key: str, value: str, line: int, faults: _Faults) -> None:
    longest = {
        "title": MAX_TITLE,
        "summary": MAX_SUMMARY,
        "menu": MAX_MENU,
        "badge": MAX_BADGE,
        "detail": MAX_BADGE,
    }
    if not value:
        faults.at(source.file, line, f"{key} is empty.")
    elif key in longest and len(value) > longest[key]:
        faults.at(source.file, line, f"{key} is over {longest[key]} characters.")
    elif key == "tone" and value not in _TONES:
        faults.at(source.file, line, f'tone is one of {", ".join(_TONES)}, not "{value}".')
    elif key in ("wide", "edit") and value not in _YES_NO:
        faults.at(source.file, line, f'{key} is yes or no, not "{value}".')


def _uncommented(source: _File, lines: Sequence[str], first: int, faults: _Faults) -> list[str]:
    """`lines` with each comment's made empty, whatever it holds, so the rest keep
    their numbers. Code keeps its own."""
    kept: list[str] = []
    fence, opened = "", 0
    for line, raw in enumerate(lines, start=first):
        shown = raw
        if fence:
            fence = "" if _closes(raw, fence) else fence
        elif not opened and (found := _FENCE.fullmatch(raw)):
            fence = found[1]
        elif opened or _COMMENT.match(raw):
            rest = raw if opened else raw.partition("<!--")[2]
            _, ends, after = rest.partition("-->")
            shown, opened = (after, 0) if ends else ("", opened or line)
        kept.append(shown)
    if opened:
        faults.at(source.file, opened, "a comment opens with <!-- and never closes.")
    return kept


def _split(
    source: _File,
    lines: Sequence[str],
    first: int,
    faults: _Faults,
    *,
    inside: str | None = None,
) -> list[_Piece]:
    """`lines`, the first of them at line `first` of the file, as parts. `inside`
    names the block they're in, which holds only words, code and pictures."""
    pieces: list[_Piece] = []
    words: _Words | None = None
    index = 0

    def put(piece: _Piece) -> None:
        nonlocal words
        words = None
        pieces.append(piece)

    while index < len(lines):
        raw, line = lines[index], first + index
        index += 1
        if raw.startswith(("```", "~~~")):
            fence = _FENCE.fullmatch(raw)
            if fence is None:
                faults.at(source.file, line, "code opens with ``` and its language, nothing else.")
                continue
            start = index
            while index < len(lines) and not _closes(lines[index], fence[1]):
                index += 1
            if index == len(lines):
                faults.at(source.file, line, f"code opens with {fence[1]} and never closes.")
            code = "\n".join(lines[start:index]).rstrip("\n")
            if not code.strip():
                faults.at(source.file, line, "a block of code is empty.")
            put(GuideCode(language=fence[2].lower(), code=code))
            index += 1
            continue
        if raw.startswith(":::"):
            index = _block(source, lines, index - 1, first, faults, put, inside=inside)
            continue
        if raw.startswith("#") and (heading := _HEADING.fullmatch(raw)) and heading[2] is not None:
            level = len(heading[1])
            if inside is not None:
                faults.at(source.file, line, f"a heading can't be inside ::: {inside}.")
            elif level not in (2, 3):
                faults.at(
                    source.file,
                    line,
                    "a heading is ## or ###: the title is the page's own #.",
                )
            else:
                title, ident = _place(source, heading[2], line, faults)
                put(GuideHeading(level=cast(Literal[2, 3], level), id=ident, title=title))
            continue
        if raw.startswith("!["):
            alone = (words is None or not words.lines or not words.lines[-1].strip()) and (
                index == len(lines) or not lines[index].strip()
            )
            if (picture := _picture(source, raw, line, faults, alone=alone)) is not None:
                put(picture)
            continue
        if _INDENTED_FENCE.match(raw):
            faults.at(source.file, line, "code starts at the line's first letter, not indented.")
        if _DEFINITION.match(raw):
            faults.at(
                source.file,
                line,
                "a link's address goes with its words, [words](address), and a note in the text.",
            )
        if words is None:
            if not raw.strip():
                continue
            words = _Words([], line)
            pieces.append(words)
        words.lines.append(raw)
    return pieces


def _closes(line: str, fence: str) -> bool:
    end = line.strip()
    return line[:1] == fence[0] and len(end) >= len(fence) and set(end) == {fence[0]}


def _block(
    source: _File,
    lines: Sequence[str],
    at: int,
    first: int,
    faults: _Faults,
    put: Callable[[_Piece], None],
    *,
    inside: str | None,
) -> int:
    """The `:::` block that opens at `lines[at]`; answers where the next part starts."""
    line = first + at
    opened = _BLOCK.fullmatch(lines[at].rstrip())
    if opened is None:
        faults.at(source.file, line, '":::" closes a block, and none is open here.')
        return at + 1
    end, fence = at + 1, ""
    while end < len(lines):
        if fence:
            fence = "" if _closes(lines[end], fence) else fence
        elif found := _FENCE.fullmatch(lines[end]):
            fence = found[1]
        elif lines[end].rstrip() == ":::":
            break
        elif lines[end].startswith(":::"):
            faults.at(
                source.file, first + end, f"a block can't be inside another (::: {opened[1]})."
            )
        end += 1
    if end == len(lines):
        faults.at(source.file, line, f"::: {opened[1]} is never closed by a line of :::.")
    if opened[1] not in _BLOCKS:
        faults.at(source.file, line, f"::: {opened[1]} isn't one of {', '.join(_BLOCKS)}.")
    elif inside is None:
        put(_Block(opened[1], (opened[2] or "").strip(), line, list(lines[at + 1 : end])))
    return end + 1


def _picture(
    source: _File, raw: str, line: int, faults: _Faults, *, alone: bool
) -> GuidePicture | None:
    found = _PICTURE.fullmatch(raw)
    if found is None or not alone:
        faults.at(
            source.file,
            line,
            "a picture is a line of its own, with a space above and below: "
            '![What it shows](/pictures/name.png "The words under it.") 1200x785',
        )
        return None
    if not found["alt"].strip():
        faults.at(source.file, line, "a picture says what it shows, for someone who can't see it.")
    src = found["src"]
    if not src.startswith("/") or src.startswith("//") or "\\" in src:
        faults.at(
            source.file,
            line,
            f"a picture is a file of the site's web app, such as /pictures/name.png, not {src}.",
        )
    if not found["width"] or not int(found["width"]) or not int(found["height"]):
        faults.at(source.file, line, "a picture gives its size after it, such as 1200x785.")
        return None
    return GuidePicture(
        src=src,
        alt=found["alt"].strip(),
        caption=(found["caption"] or "").strip() or None,
        width=int(found["width"]),
        height=int(found["height"]),
    )


def _load(source: _File, faults: _Faults) -> None:
    lines = source.text.split("\n")
    body = _facts(source, lines, faults)
    shown = _uncommented(source, lines[body:], body + 1, faults)
    source.pieces = _split(source, shown, body + 1, faults)
    # A choice's two headings are places of the page too, and links may name them.
    for piece in source.pieces:
        if isinstance(piece, _Block) and piece.kind == "choose":
            for title, line, _ in _titled(piece):
                _place(source, title, line, _Faults())


def _titled(block: _Block) -> list[tuple[str, int, list[str]]]:
    """A block's parts: each `== ` line's words, its line, and what's under it. Lines
    before the first are under an empty title."""
    parts: list[tuple[str, int, list[str]]] = [("", block.line + 1, [])]
    fence = ""
    for offset, raw in enumerate(block.lines, start=1):
        if fence:
            fence = "" if _closes(raw, fence) else fence
        elif found := _FENCE.fullmatch(raw):
            fence = found[1]
        elif opened := _PART.fullmatch(raw.rstrip()):
            parts.append((opened[1].strip(), block.line + offset, []))
            continue
        parts[-1][2].append(raw)
    if not any(raw.strip() for raw in parts[0][2]):
        parts.pop(0)
    return parts


# --- the second pass: what the page draws ---------------------------------------------------


class _Maker:
    """Makes one file's parts, with every guide's address and places known."""

    def __init__(self, source: _File, files: Mapping[str, _File], faults: _Faults) -> None:
        self.source = source
        self.files = files
        self.faults = faults

    def parts(self) -> list[Any]:
        return self.made(self.source.pieces)

    def made(self, pieces: Iterable[_Piece]) -> list[Any]:
        """The parts, less any words that come to nothing, such as a comment."""
        parts = [self.part(piece) for piece in pieces]
        return [each for each in parts if not isinstance(each, GuideWords) or each.html]

    def part(self, piece: _Piece) -> Any:
        if isinstance(piece, _Words):
            return GuideWords(html=self.html(piece.lines, piece.line))
        if isinstance(piece, _Block):
            return self.block(piece)
        return piece

    # --- words ---

    def html(self, lines: Sequence[str], line: int) -> str:
        made = markdown.render("\n".join(lines))
        if _ANY_HEADING.search(made):
            self.faults.at(
                self.source.file,
                line,
                "the words from here on make a heading with no address: write it as "
                '"## Its words", on a line of its own.',
            )
        if "<img" in made:
            self.faults.at(
                self.source.file, line, "a picture is a line of its own, not among the words."
            )

        def there(found: re.Match[str]) -> str:
            href = self.link(html.unescape(found[2]), lines, line)
            return f'{found[1]}{html.escape(href)}"'

        return _LINK.sub(there, made)

    def link(self, href: str, lines: Sequence[str], line: int) -> str:
        """Where a link in the words goes: a guide's file as its address, the rest as written."""
        if _ELSEWHERE.match(href):
            return href
        line = next((line + n for n, raw in enumerate(lines) if f"({href}" in raw), line)
        target, hashed, place = href.partition("#")
        if target.startswith("/"):
            if target == ROOT or target.startswith(f"{ROOT}/"):
                self.faults.at(
                    self.source.file,
                    line,
                    f"link to a guide by its file, not its address: {href}.",
                )
            return href
        if target:
            name = posixpath.normpath(posixpath.join(posixpath.dirname(self.source.name), target))
            to = self.files.get(name.removesuffix(".md")) if name.endswith(".md") else None
            if to is None:
                self.faults.at(
                    self.source.file,
                    line,
                    f"{target} isn't a guide's file, such as install.md or ../install.md.",
                )
                return href
        else:
            to = self.source
        if hashed and place not in to.places:
            self.faults.at(self.source.file, line, f"{to.file} has no place called #{place}.")
        return f"{to.path if target else ''}{'#' + place if hashed else ''}"

    # --- blocks ---

    def block(self, block: _Block) -> Any:
        made: Callable[[_Block], Any] = getattr(self, f"_{block.kind}")
        if block.label and block.kind != "tabs":
            self.faults.at(
                self.source.file,
                block.line,
                f'::: {block.kind} takes no words after it: "{block.label}".',
            )
        return made(block)

    def simple(self, lines: Sequence[str], line: int, kind: str) -> list[Any]:
        parts = self.made(_split(self.source, lines, line, self.faults, inside=kind))
        if not parts:
            self.faults.at(self.source.file, line, f"this part of ::: {kind} is empty.")
        return parts

    def words_only(self, lines: Sequence[str], line: int, kind: str) -> str:
        """The HTML of a part that holds words and nothing else."""
        parts = self.simple(lines, line, kind)
        if any(not isinstance(part, GuideWords) for part in parts):
            self.faults.at(
                self.source.file, line, f"::: {kind} holds words: no code block, no picture."
            )
        return "".join(part.html for part in parts if isinstance(part, GuideWords))

    def titled(self, block: _Block, need: str, enough: Callable[[int], bool]) -> Any:
        parts = _titled(block)
        if any(not title for title, _, _ in parts) or not enough(len(parts)):
            self.faults.at(self.source.file, block.line, f"::: {block.kind} {need}.")
            return []
        names = [title for title, _, _ in parts]
        for title, line, _ in parts:
            if names.count(title) > 1:
                self.faults.at(self.source.file, line, f'"== {title}" is in this block twice.')
        return parts

    def _say(self, block: _Block) -> GuideSay:
        paragraphs = re.split(r"\n\s*\n", "\n".join(block.lines).strip())
        text = "\n\n".join(_SPACES.sub(" ", each).strip() for each in paragraphs)
        if not text:
            self.faults.at(self.source.file, block.line, "::: say has nothing to say.")
        return GuideSay(text=text)

    def _note(self, block: _Block) -> GuideNote:
        return GuideNote(
            careful=block.kind == "careful",
            parts=self.simple(block.lines, block.line + 1, block.kind),
        )

    _careful = _note

    def _tabs(self, block: _Block) -> GuideTabs:
        if not block.label:
            self.faults.at(
                self.source.file,
                block.line,
                '::: tabs says what\'s chosen: "::: tabs Your AI tool".',
            )
        parts = self.titled(
            block, 'has two or more parts, each under "== Its name"', lambda n: n > 1
        )
        return GuideTabs(
            label=block.label,
            tabs=[
                GuideTab(title=_inline(title), parts=self.simple(lines, line + 1, "tabs"))
                for title, line, lines in parts
            ],
        )

    def _choose(self, block: _Block) -> GuideChoose:
        parts = self.titled(block, 'has two parts, each under "== Heading"', lambda n: n == 2)
        # Its places were kept in the first pass, faults and all, so only the words are new.
        made = []
        for title, line, lines in parts:
            own = _OWN_ID.fullmatch(title)
            words = _inline(own[1] if own else title)
            ident = own[2] if own else _slug(words)
            if self.source.places.get(ident) != line:
                again = _File(self.source.name, "", places=dict(self.source.places))
                _place(again, title, line, self.faults)
            made.append(
                GuideChoice(id=ident, title=words, html=self.words_only(lines, line + 1, "choose"))
            )
        nothing = GuideChoice(id="", title="", html="")
        yes, no = made if len(made) == 2 else (nothing, nothing)
        return GuideChoose(yes=yes, no=no)

    def _rows(self, block: _Block) -> GuideRows:
        parts = self.titled(block, 'has rows, each under "== Its name"', lambda n: n > 0)
        return GuideRows(
            rows=[
                GuideRow(title=_inline(title), html=self.words_only(lines, line + 1, "rows"))
                for title, line, lines in parts
            ]
        )


# --- a guide's words, once made -------------------------------------------------------------


def _texts(parts: Iterable[Any]) -> Iterable[str]:
    """Every part's words, as HTML or escaped text."""
    for part in parts:
        match part:
            case GuideWords():
                yield part.html
            case GuideCode():
                yield html.escape(part.code)
            case GuidePicture():
                yield html.escape(part.caption or "")
            case GuideHeading():
                yield html.escape(part.title)
            case GuideSay():
                yield html.escape(part.text)
            case GuideNote():
                yield from _texts(part.parts)
            case GuideTabs():
                for tab in part.tabs:
                    yield html.escape(tab.title)
                    yield from _texts(tab.parts)
            case GuideChoose():
                for choice in (part.yes, part.no):
                    yield html.escape(choice.title)
                    yield choice.html
            case GuideRows():
                for row in part.rows:
                    yield html.escape(row.title)
                    yield row.html


def _plain(texts: Iterable[str]) -> str:
    """The words without their tags, a space where a block ends, as search reads them."""
    spaced = _EDGE.sub(" <", " ".join(texts))
    return _SPACES.sub(" ", html.unescape(nh3.clean(spaced, tags=set()))).strip()


# --- the folder, the menu and the book ------------------------------------------------------


def _files(folder: Path, faults: _Faults) -> dict[str, _File]:
    """Every guide in the folder, one folder deep, by name."""
    if not folder.is_dir():
        raise ValueError(f"docs' folder of guides isn't there: {folder}.")
    found: dict[str, _File] = {}
    for at in sorted(folder.rglob("*.md")):
        inside = at.relative_to(folder)
        name = inside.with_suffix("").as_posix()
        if at.name == "README.md" or any(part.startswith(("_", ".")) for part in inside.parts):
            continue
        if len(inside.parts) > 2:
            faults.append(f"{inside.as_posix()}: a guide is one folder deep at most.")
            continue
        if not all(_NAME.fullmatch(part) for part in name.split("/")):
            faults.append(
                f"{inside.as_posix()}: a name is lowercase letters, digits and single hyphens."
            )
            continue
        try:
            text = at.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            faults.append(f"{inside.as_posix()}: it isn't saved as UTF-8.")
            continue
        found[name] = _File(name, text)
    paths: dict[str, str] = {}
    for name in found:
        if (other := paths.setdefault(path_of(name), name)) != name:
            faults.append(f"{name}.md: {path_of(name)} is {other}.md's address too.")
    return found


def _menu(
    parts: Sequence[MenuPart], files: Mapping[str, _File], faults: _Faults
) -> tuple[DocsMenu, list[str], dict[str, str]]:
    """The menu, every guide in its order, and each one's next: a folder's guides
    have none, since they're looked up, not read through."""
    order: list[str] = []
    following: dict[str, str] = {}

    def take(name: str, where: str) -> _File | None:
        if name not in files:
            faults.append(f"the menu's {where} names {name}, and there's no {name}.md.")
            return None
        if name in order:
            faults.append(f"the menu names {name} twice.")
            return None
        order.append(name)
        return files[name]

    sections = []
    for part in parts:
        pages: list[DocsMenuPage] = []
        before: str | None = None
        for entry in part.pages:
            folder = entry if isinstance(entry, MenuFolder) else None
            name = f"{folder.name}/{INDEX}" if folder else cast(str, entry)
            source = take(name, f'"{part.title}"')
            under = []
            if folder is not None:
                names = [f"{folder.name}/{each}" for each in folder.pages] or sorted(
                    (each for each in files if each.startswith(f"{folder.name}/") and each != name),
                    key=lambda each: (files[each].short.casefold(), each),
                )
                under = [kept for each in names if (kept := take(each, f"Folder({folder.name!r})"))]
            if source is None:
                continue
            if before is not None:
                following[before] = name
            before = name
            pages.append(
                DocsMenuPage(
                    title=source.short,
                    path=source.path,
                    pages=[GuideLink(title=each.short, path=each.path) for each in under],
                )
            )
        sections.append(DocsMenuSection(title=part.title.strip(), pages=pages))
    for name in files:
        if name not in order:
            faults.append(f"{name}.md: the menu doesn't name it, so nobody would find it.")
    return DocsMenu(sections=[each for each in sections if each.pages]), order, following


def _moved(given: Mapping[str, str], files: Mapping[str, _File], faults: _Faults) -> dict[str, str]:
    paths = {source.path for source in files.values()}
    moved = {}
    for old, new in given.items():
        parts = old.split("/") if isinstance(old, str) else []
        if not 1 <= len(parts) <= 2 or not all(_OLD_NAME.fullmatch(part) for part in parts):
            faults.append(f"moved: {old!r} isn't an old guide's name, such as 'setup'.")
        elif new not in files:
            faults.append(f"moved: {old} goes to {new}, and there's no {new}.md.")
        elif path_of(old) in paths:
            faults.append(f"moved: {old} is a guide's address still.")
        else:
            moved[path_of(old)] = files[new].path
    return moved


def read(
    folder: Path,
    menu: Sequence[MenuPart],
    *,
    edit: str | None = None,
    moved: Mapping[str, str] | None = None,
) -> Book:
    """The site's guides, read and checked. ValueError tells every fault there is."""
    faults = _Faults()
    files = _files(folder, faults)
    for source in files.values():
        _load(source, faults)
    listed, order, following = _menu(menu, files, faults)
    old = _moved(moved or {}, files, faults)
    made: dict[str, Kept] = {}
    for name in [*order, *(each for each in files if each not in order)]:
        source = files[name]
        parts = _Maker(source, files, faults).parts()
        if faults:
            continue
        facts = source.facts
        wide = _YES_NO[facts.get("wide", "no")]
        after = files.get(following.get(name, ""))
        guide = Guide(
            path=source.path,
            title=facts["title"],
            summary=facts["summary"],
            badge=facts.get("badge"),
            tone=cast(Tone, facts.get("tone", "neutral")),
            detail=facts.get("detail"),
            wide=wide,
            contents=(
                []
                if wide
                else [
                    GuidePlace(id=part.id, title=_NUMBERED.sub("", part.title, count=1))
                    for part in parts
                    if isinstance(part, GuideHeading) and part.level == 2
                ]
            ),
            parts=parts,
            next=GuideLink(title=after.short, path=after.path) if after else None,
            edit=(
                edit.replace("{file}", source.file)
                if edit and _YES_NO[facts.get("edit", "yes")]
                else None
            ),
        )
        made[source.path] = Kept(
            guide,
            _plain([html.escape(guide.summary), *_texts(parts)]),
            hashlib.sha256(source.text.encode()).hexdigest(),
        )
    if faults:
        raise ValueError(
            f"docs can't use the guides in {folder}:\n" + "\n".join(f"  {each}" for each in faults)
        )
    if made and ROOT not in made:
        old.setdefault(ROOT, files[order[0]].path)
    return Book(MappingProxyType(made), listed, MappingProxyType(old))
