"""What the site's code gives community (hook 12, decision 0082): its own words
for the lines that say who talks there (decision 0107). Given none,
community says its own, which fit any site. In the site's `app/site/options.py`:

    from community.public import Options
    OPTIONS = {
        "community": Options(
            lead="Talk music with the band and other fans. Free to join.",
            messages_lead="Talk one to one with the band and other fans.",
            some_post="Only the band posts here.",
            artists_only="The band only",
        )
    }
"""

from __future__ import annotations

from dataclasses import dataclass

from kernel import site_options

#: The longest a line may be: the page's description is the first.
MOST = 200


@dataclass(frozen=True)
class Options:
    """The site's own words on community's pages, each one line."""

    #: The line under the Community page's heading, and the page's description.
    lead: str = "Talk with other members, live."
    #: The line under the Messages page's heading.
    messages_lead: str = "Talk one to one with other members."
    #: Under a channel only some roles post in, for a reader who can't.
    some_post: str = "Only some members can post here."
    #: Who posts in a channel only the artist role does, in Channels' list on
    #: the admin: None says the role's name, "Artist only".
    artists_only: str | None = None

    def __post_init__(self) -> None:
        for part in ("lead", "messages_lead", "some_post", "artists_only"):
            value = getattr(self, part)
            if part == "artists_only" and value is None:
                continue
            if (
                not isinstance(value, str)
                or value != value.strip()
                or not value.isprintable()
                or not 1 <= len(value) <= MOST
            ):
                raise ValueError(
                    f"community's {part} is one line of 1 to {MOST} characters, "
                    f"with no space at its ends: not {value!r}."
                )


def given() -> Options:
    """The site's options, or the defaults when it gives none."""
    found = site_options("community")
    return found if isinstance(found, Options) else Options()
