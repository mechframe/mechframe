"""What the site's code gives docs (hook 12, decision 0082): the folder its
guides are in, the menu, where a change to a guide is suggested, and the old
addresses that moved.

    "docs": Docs(
        folder=Path(__file__).parent / "guides",
        menu=(
            Section("Start here", ("install", "first-site")),
            Section("Modules", (Folder("modules"), "every-site")),
        ),
        edit="https://github.com/acme/site/edit/main/backend/app/site/guides/{file}",
        moved={"setup": "install"},
    )

A guide is named as its file is, without `.md`: `install`, `modules/blog`.
`Folder("modules")` is one line of the menu, the folder's `index.md`, and its
guides show under it while the reader is on one of them: in the order `pages`
gives, or by name. A site with none of them has no `/docs`.

The files are read and checked as the value is made (`docs.guides`), so a
broken guide stops the site's tests and its start, with every fault told at
once by its file and line.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from docs import guides
from kernel import site_options

#: An https address, with the guide's file put where it says {file}.
_EDIT = re.compile(r"https://[^\s\\/{}]+/[^\s\\{}]*\{file\}[^\s\\{}]*")


def _names(value: object, what: str) -> tuple[str, ...]:
    if not isinstance(value, tuple) or not all(isinstance(each, str) for each in value):
        raise ValueError(f"docs' {what} is a tuple of guides' names, not {value!r}.")
    return value


@dataclass(frozen=True)
class Folder:
    """A folder of guides, drawn as its `index.md` with the others under it."""

    name: str
    pages: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _names(self.pages, f"Folder({self.name!r}) pages")


@dataclass(frozen=True)
class Section:
    """A part of the menu: its title, and its guides in order."""

    title: str
    pages: tuple[str | Folder, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.title, str) or not self.title.strip():
            raise ValueError("A section of docs' menu needs a title.")
        if not isinstance(self.pages, tuple) or not all(
            isinstance(each, str | Folder) for each in self.pages
        ):
            raise ValueError(
                f"The pages of docs' section {self.title!r} are a tuple of guides' names and "
                f"Folders, not {self.pages!r}."
            )


@dataclass(frozen=True)
class Docs:
    """A site's guides: read, checked and made as this is."""

    folder: Path
    menu: tuple[Section, ...]
    edit: str | None = None
    moved: Mapping[str, str] = field(default_factory=dict)
    #: What the files made: the pages, the menu and the old addresses.
    book: guides.Book = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if not isinstance(self.menu, tuple) or not all(
            isinstance(each, Section) for each in self.menu
        ):
            raise ValueError(f"docs' menu is a tuple of Sections, not {self.menu!r}.")
        if self.edit is not None and not (
            isinstance(self.edit, str) and _EDIT.fullmatch(self.edit)
        ):
            raise ValueError(
                "docs' edit is an https address with {file} where the guide's file goes, "
                f"not {self.edit!r}."
            )
        menu = [
            guides.MenuPart(
                section.title,
                [
                    (
                        guides.MenuFolder(entry.name, entry.pages)
                        if isinstance(entry, Folder)
                        else entry
                    )
                    for entry in section.pages
                ],
            )
            for section in self.menu
        ]
        object.__setattr__(
            self,
            "book",
            guides.read(Path(self.folder), menu, edit=self.edit, moved=dict(self.moved)),
        )


def given() -> guides.Book:
    """The site's guides, or a book with none when it gives no options."""
    found = site_options("docs")
    return found.book if isinstance(found, Docs) else guides.EMPTY
