"""What docs answers (`dev plans/contracts/docs.md` §2): the menu, and a guide
as a list of parts, each named by its `kind`. A part's `html` is made and
cleaned by the kernel (`kernel.markdown`); everything else is plain text, which
the page draws as text. A guide's answer is made once, as the site starts
(`docs.guides`), and never changes until the next start."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from kernel.answers import Answer

Tone = Literal["neutral", "success", "warning", "danger", "info"]


class GuideWords(Answer):
    kind: Literal["words"] = "words"
    html: str


class GuideCode(Answer):
    kind: Literal["code"] = "code"
    #: What the fence names, such as `python`; empty when it names nothing.
    language: str
    code: str


class GuidePicture(Answer):
    kind: Literal["picture"] = "picture"
    #: A path on this site: a file of its web app.
    src: str
    alt: str
    #: The words under it, or none.
    caption: str | None
    width: int
    height: int


#: What a tab or a note may hold.
SimplePart = Annotated[GuideWords | GuideCode | GuidePicture, Field(discriminator="kind")]


class GuideHeading(Answer):
    kind: Literal["heading"] = "heading"
    level: Literal[2, 3]
    #: The place it is in the page: /docs/install#need.
    id: str
    title: str


class GuideSay(Answer):
    kind: Literal["say"] = "say"
    text: str


class GuideNote(Answer):
    kind: Literal["note"] = "note"
    careful: bool
    parts: list[SimplePart]


class GuideTab(Answer):
    title: str
    parts: list[SimplePart]


class GuideTabs(Answer):
    kind: Literal["tabs"] = "tabs"
    #: What's being chosen, for a screen reader: "Your AI tool".
    label: str
    tabs: list[GuideTab]


class GuideChoice(Answer):
    id: str
    title: str
    html: str


class GuideChoose(Answer):
    kind: Literal["choose"] = "choose"
    #: The first list, for it, and the second, against.
    yes: GuideChoice
    no: GuideChoice


class GuideRow(Answer):
    title: str
    html: str


class GuideRows(Answer):
    kind: Literal["rows"] = "rows"
    rows: list[GuideRow]


GuidePart = Annotated[
    GuideWords
    | GuideCode
    | GuidePicture
    | GuideHeading
    | GuideSay
    | GuideNote
    | GuideTabs
    | GuideChoose
    | GuideRows,
    Field(discriminator="kind"),
]


class GuideLink(Answer):
    title: str
    path: str


class GuidePlace(Answer):
    id: str
    title: str


class Guide(Answer):
    """One guide, as the page draws it."""

    path: str
    title: str
    #: The line under the title, which search engines show too.
    summary: str
    badge: str | None
    tone: Tone
    #: Quiet words after the badge, such as "Version 0.1.14".
    detail: str | None
    #: No "On this page", and the room it took.
    wide: bool
    contents: list[GuidePlace]
    parts: list[GuidePart]
    #: The next guide in its section of the menu.
    next: GuideLink | None
    #: Where a change to it is suggested.
    edit: str | None


class DocsMenuPage(GuideLink):
    #: The guides under a folder's own page.
    pages: list[GuideLink]


class DocsMenuSection(Answer):
    title: str
    pages: list[DocsMenuPage]


class DocsMenu(Answer):
    """The side menu; no sections while the site has no guides."""

    sections: list[DocsMenuSection]
