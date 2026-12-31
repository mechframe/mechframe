"""seo's settings, bodies and answers (contract §2)."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from kernel import Answer, When
from seo.models import MAX_PATH

#: A colour as the browser reads it from the theme, `#rrggbb`.
Hex = Annotated[str, StringConstraints(pattern=r"^#[0-9a-f]{6}$")]
Fault = Literal[
    "closed",
    "title",
    "description",
    "same_title",
    "hidden",
    "heading",
    "words",
    "same_description",
    "picture",
    "alt",
    "long_title",
    "long_description",
]
#: Every fault, or the pages with any, or the ones with none.
Show = Literal[Fault, "to_fix", "ready"]
Path = Annotated[str, StringConstraints(min_length=1, max_length=MAX_PATH, pattern=r"^/[^\x00]*$")]


class Colours(BaseModel):
    """What a picture is drawn in. Machined Light's, the default theme, until someone turns the
    rule on or makes one, which sends the site's own."""

    model_config = ConfigDict(extra="forbid", strict=True)

    ground: Hex = "#f3f3f1"
    ink: Hex = "#2c2b28"
    accent: Hex = "#c93a0c"


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    #: Make a picture for every page that has none.
    make_pictures: bool = False
    #: The colours the rule draws in: the theme's, as they were when it was turned on.
    colours: Colours = Field(default_factory=Colours)


_ON_SEO = "Change it on SEO."
#: Saved by seo's own route alone, which reads the colours from the page it's on.
OWN_ROUTE = {"make_pictures": _ON_SEO, "colours": _ON_SEO}


class LookAt(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    path: Path


class MakePicture(LookAt):
    #: The theme's, as the browser reads them. Machined Light's when it can't.
    colours: Colours = Field(default_factory=Colours)


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    on: bool
    colours: Colours = Field(default_factory=Colours)


class SeoPageView(Answer):
    path: str
    #: Its canonical, absolute. None for one that doesn't open.
    url: str | None
    #: Whose it is: "Blog", or the site's name for its own pages.
    owner: str
    owner_name: str
    kind: Literal["page", "file", "closed", "moved", "none", "failed"]
    status: int
    moved_to: str | None
    title: str | None
    description: str | None
    #: The picture it's shared with, absolute: its own, one `made` here, or the site's.
    image: str | None
    image_from: Literal["page", "made", "site"] | None
    words: int
    #: Pictures among its words that say nothing to someone who can't see them.
    unsaid: int
    #: The worst first; none for a page that's ready.
    faults: list[Fault]
    #: The other pages with its title, and its description: three at most.
    same_title_as: list[str]
    same_description_as: list[str]
    #: Where in the admin it's written, for one that isn't in the site's code.
    editor: str | None
    #: Whether a picture of its title can be drawn: the typeface has its letters.
    drawable: bool
    looked_at: When


class SeoPages(Answer):
    items: list[SeoPageView]
    next_cursor: str | None


class SeoLooked(Answer):
    #: When the whole site was last looked at. None before the first time.
    at: When | None
    #: One is waiting or going on now.
    running: bool
    #: Why the newest one didn't finish: the jobs worker isn't told the site's
    #: pages, or something broke.
    failed: Literal["not_served", "error"] | None
    #: Pages the sitemap lists past the ones a look takes.
    left_out: int


class SeoPictures(Answer):
    #: Whether the rule is on, and the colours it draws in.
    on: bool
    colours: Colours
    #: Pictures in use now.
    made: int
    #: Pages still to be given one by the rule.
    waiting: int
    #: Whether the site has a public bucket to keep them in.
    can: bool


class SeoSite(Answer):
    #: The site's name and address, as its pages say them.
    name: str
    url: str
    looked: SeoLooked
    pages: int
    ready: int
    #: How many pages have each fault, those that any has.
    faults: dict[Fault, int]
    #: The whole site asks search engines to stay away (ROBOTS_NOINDEX).
    hidden: bool
    description: str | None
    card_image: str | None
    logo: str | None
    #: Whether AI crawlers may read it (Settings, Site).
    crawlers: bool
    pictures: SeoPictures
