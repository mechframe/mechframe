"""feeds' settings, bodies and answers (contract §2)."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from kernel import Answer, When

#: A type of content, `blog.post`.
Kind = Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]+\.[a-z0-9_-]+$", max_length=100)]
Most = Annotated[int, Field(ge=10, le=50)]


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    #: The kinds that are in no feed. A module added later is in: its kind isn't here.
    left_out: list[Kind] = ["pages.page"]
    #: Whether a thing whose page gives its words, as a post's does, carries them all.
    whole: bool = True
    #: How many things a feed holds.
    most: Most = 20


_ON_FEEDS = "Change it on Feeds."
#: Saved by feeds' own route alone: the page there says what each kind is.
OWN_ROUTE = {"left_out": _ON_FEEDS, "whole": _ON_FEEDS, "most": _ON_FEEDS}


class FeedsSave(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    #: The version the page was read at.
    version: Annotated[int, Field(ge=0)]
    #: Every kind that's in, by type.
    kinds: Annotated[list[Kind], Field(max_length=200)]
    whole: bool
    most: Most


class Newest(Answer):
    title: str
    url: str
    at: When


class KindView(Answer):
    type: str
    #: "Posts".
    name: str
    #: The name of the module it's from: "Blog".
    module: str
    on: bool
    #: Its feed's whole address, which is nowhere while it's not `on`.
    url: str
    newest: Newest | None


class FeedsView(Answer):
    version: int
    #: The address of the one that holds everything.
    url: str
    kinds: list[KindView]
    whole: bool
    most: int
