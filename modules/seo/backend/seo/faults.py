"""What's missing from a page, and how much each thing matters (contract §2). All
of it is read from what the site answered: nothing here asks a database or
another site.

A length is the kit's own limit for a search title and description
(`SearchFields`), not a rule of Google's, which cuts each to the width it has.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Final

from kernel import server_copy

#: The kit's `SEARCH_TITLE_MAX` and `SEARCH_DESCRIPTION_MAX`.
MAX_TITLE: Final = 70
MAX_DESCRIPTION: Final = 160

#: Each fault and its weight: the pages with the most come first, and one that
#: doesn't open before any other, however much the others lack.
FAULTS: Final[dict[str, int]] = {
    "closed": 1000,
    "title": 100,
    "description": 60,
    "same_title": 50,
    "hidden": 50,
    "heading": 40,
    "words": 40,
    "same_description": 30,
    "picture": 20,
    "alt": 15,
    "long_title": 5,
    "long_description": 5,
}
#: The two that take another page to see (`service.compare`).
SHARED: Final = ("same_title", "same_description")

_HEADINGS = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})


@dataclass
class Words:
    """What a page's words hold: its first heading, how many words come under its
    headings, and how many of its pictures say nothing to someone who can't see them."""

    heading: str = ""
    count: int = 0
    unsaid: int = 0
    _in: list[str] = field(default_factory=list, repr=False)


class _Reader(HTMLParser):
    """Reads the kernel's cleaned words (`server_copy.words`), whose tags close."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.words = Words()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _HEADINGS:
            self.words._in.append(tag)
        elif tag == "img" and not (dict(attrs).get("alt") or "").strip():
            self.words.unsaid += 1

    def handle_endtag(self, tag: str) -> None:
        if self.words._in and self.words._in[-1] == tag:
            self.words._in.pop()

    def handle_data(self, data: str) -> None:
        said = data.split()
        if not self.words._in:
            self.words.count += len(said)
        elif self.words._in[-1] == "h1" and said:
            self.words.heading = " ".join([self.words.heading, *said]).strip()


def words_of(markup: str) -> Words:
    reader = _Reader()
    reader.feed(markup)
    reader.close()
    return reader.words


def of(read: server_copy.Read, words: Words) -> list[str]:
    """What's wrong with a page by itself, the worst first."""
    if read.page is None:
        return ["closed"]
    title, description = read.page.title.strip(), read.page.description.strip()
    found = {
        "title": not title,
        "description": not description,
        "hidden": read.page.noindex,
        "heading": not words.heading,
        "words": words.count == 0,
        "picture": read.image is None,
        "alt": words.unsaid > 0,
        "long_title": len(title) > MAX_TITLE,
        "long_description": len(description) > MAX_DESCRIPTION,
    }
    return [fault for fault in FAULTS if found.get(fault, False)]


def weight(faults: list[str]) -> int:
    return sum(FAULTS[fault] for fault in faults)
