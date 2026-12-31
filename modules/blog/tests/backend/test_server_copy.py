"""A post's server copy: which of its words are the post's own (decision 0161)."""

from __future__ import annotations

import pytest
from blog import service
from blog.server_copy import PAGES
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import server_copy

from ..conftest import slug

pytestmark = pytest.mark.db


async def test_a_posts_own_words_are_its_body_alone(db: AsyncSession) -> None:
    post = await service.create(
        db, {"title": "Ten years", "slug": slug(), "body": "Hello **there**."}, by=None
    )
    await service.publish(db, post.id, None, by=None)
    await db.commit()

    page = await PAGES.page(db, "/blog/:slug", {"slug": post.slug})
    assert isinstance(page, server_copy.Page)
    assert page.text is not None
    assert "<strong>there</strong>" in str(page.text)
    assert str(page.text) in str(page.words)
    # The title and the byline are around them, and a feed has its own.
    assert "Ten years" in str(page.words)
    assert "Ten years" not in str(page.text)

    board = await PAGES.page(db, "/blog", {})
    assert isinstance(board, server_copy.Page)
    assert board.text is None
