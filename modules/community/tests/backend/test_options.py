"""The site's own words on community's pages (0.3.1, hook 12, decision 0107):
`Options` in the site's `app/site/options.py` gives the Community page's line,
the Messages page's, the line under a channel only some roles post in, and how Channels names one
only the artists post in. With none given community says its own, which fit any
site; a blank, long or broken value is refused as it's made."""

from __future__ import annotations

from collections.abc import Iterator

import community
import pytest
from community import server_copy, service
from community.public import Options
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import server_copy as kernel_server_copy
from kernel.options import install

pytestmark = pytest.mark.db

LEAD = "Talk with other members, live."
MESSAGES_LEAD = "Talk one to one with other members."
SOME_POST = "Only some members can post here."
CREW = Options(
    lead="Talk shop with the crew. Free to join.",
    messages_lead="Talk one to one with the crew.",
    some_post="Only the crew posts here.",
    artists_only="The crew only",
)


@pytest.fixture
def crew() -> Iterator[None]:
    """A site whose code gives community its own words."""
    install({"community": CREW})
    yield
    install({})


async def test_with_none_given_the_words_fit_any_site(db: AsyncSession) -> None:
    overview = await service.overview(db, service.VISITOR)
    assert (overview["lead"], overview["some_post"]) == (LEAD, SOME_POST)
    assert overview["messages_lead"] == MESSAGES_LEAD
    assert (await service.admin_channels(db))["artists_only"] is None


async def test_the_site_gives_its_own(db: AsyncSession, crew: None) -> None:
    overview = await service.overview(db, service.VISITOR)
    assert (overview["lead"], overview["some_post"]) == (CREW.lead, CREW.some_post)
    assert overview["messages_lead"] == CREW.messages_lead
    assert (await service.admin_channels(db))["artists_only"] == "The crew only"


async def test_a_crawler_reads_the_sites_line_as_its_visitors_do(
    db: AsyncSession, crew: None
) -> None:
    pages = server_copy.CommunityPages()
    hub = await pages.page(db, "/community", {})
    assert isinstance(hub, kernel_server_copy.Page)
    assert hub.description == CREW.lead
    assert CREW.lead in str(hub.words)
    assert LEAD not in str(hub.words)
    assert hub.data[0]["description"] == CREW.lead
    entry = next(each for each in await pages.sitemap(db) if each.path == "/community")
    assert entry.description == CREW.lead


def test_the_start_takes_this_type() -> None:
    assert community.SITE_OPTIONS is Options


@pytest.mark.parametrize("part", ["lead", "messages_lead", "some_post", "artists_only"])
@pytest.mark.parametrize("value", ["", "  ", " spaced ", "two\nlines", "x" * 201, 7])
def test_a_bad_value_is_refused_as_its_made(part: str, value: object) -> None:
    with pytest.raises(ValueError, match=f"community's {part}"):
        Options(**{part: value})  # type: ignore[arg-type]
