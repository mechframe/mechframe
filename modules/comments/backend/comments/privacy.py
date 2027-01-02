"""Export and erase (hook 7, decision 0052): a person's comments are those of
their account, and a guest's under the account's address, compared as
contact compares it. Erase takes each away as staff's delete does: the words
gone, "This comment was removed." left where approved replies hang on it
(`dev plans/contracts/comments.md` §2)."""

from __future__ import annotations

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from comments import service
from comments.models import Comment, Guest
from kernel import made_up, privacy

#: What a test copy makes of each column (hook 21). A guest's sealed link works on the
#: live site, so it doesn't come along.
MADE_UP: made_up.MadeUp = {
    "comments_comment": {
        "guest_name": made_up.name_by("guest_id"),
        "body": made_up.WORDS,
        "html": made_up.html_of("body"),
        **made_up.kept("target_type", "status", "reason"),
    },
    "comments_guest": {
        "email": made_up.EMAIL,
        "email_normal": made_up.EMAIL,
        "token_hash": made_up.NOTHING,
        "token_sealed": made_up.NOTHING,
    },
}


def _theirs(subject: privacy.Subject):  # type: ignore[no-untyped-def]
    guest_ids = select(Guest.id).where(Guest.email_normal == service.normal(subject.email))
    return or_(Comment.author_id == subject.user_id, Comment.guest_id.in_(guest_ids))


async def export_user_data(db: AsyncSession, subject: privacy.Subject) -> privacy.Exported:
    rows = await db.scalars(
        select(Comment).where(_theirs(subject)).order_by(Comment.created_at, Comment.id)
    )
    return {"comments": [dict(service.as_mapping(row)) for row in rows]}


async def delete_user_data(db: AsyncSession, subject: privacy.Subject) -> None:
    rows = list(
        await db.scalars(
            select(Comment)
            .where(_theirs(subject))
            .order_by(Comment.parent_id.is_(None), Comment.created_at)
        )
    )
    # Replies first, so a top-level comment knows whether any of its replies stayed.
    for row in rows:
        await service.remove(db, row, keep_words=False)
        await db.flush()
    for row in rows:
        if row in db and row.status == "removed":
            row.author_id, row.guest_id, row.guest_name = None, None, None
    await db.execute(delete(Guest).where(Guest.email_normal == service.normal(subject.email)))
