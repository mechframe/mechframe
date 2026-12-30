"""An unsent email's versions, and the trash (kernel.revisions, hook 15,
decision 0134; `dev plans/contracts/revisions.md`).

**A version** is what the editor saves: the subject, the preview text, the kind
and the body. When it goes out isn't in it.

**Brought back,** it goes through the module's own save, so an email that's
sending or sent refuses it, and a scheduled one goes out as it now reads.

**Out of the trash,** an email is a draft with its id, whatever became of its
post meanwhile. One that a copy of the site was restored halfway through
(decision 0126) still knows who had it, so sent again it skips them: the trash
keeps those subscribers' ids and never an address, and one removed from the list
since is set aside anyway.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from datetime import datetime
from typing import Any, ClassVar

from sqlalchemy import func, literal, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from campaigns import service
from campaigns.models import MAX_SUBJECT, Delivery, Email, Subscriber
from campaigns.schemas import CampaignEmailChange, one_line
from kernel import clock, revisions

#: The kinds as the editor names them.
KINDS = {"newsletter": "Newsletter", "release": "Release announcement"}


def _at(text: str | None) -> datetime | None:
    return datetime.fromisoformat(text) if text else None


def _subject(kept: str) -> str:
    """The subject as it was, or on one line: one saved before that was the rule
    may hold what the mailer can't send."""
    try:
        line = one_line(kept)
    except ValueError:
        line = service.plain_line(kept)[:MAX_SUBJECT]
    return line or "Untitled email"


class Emails(revisions.Source):
    type = service.EMAIL_TYPE
    label = "Newsletter"
    edit = service.EMAIL_PERMISSION
    delete = service.EMAIL_PERMISSION
    link = "/admin/campaigns/{id}"
    labels: ClassVar[Mapping[str, str]] = {
        "subject": "Subject",
        "preview": "Preview text",
        "kind": "Kind",
        "body": "Email body",
    }

    async def fields(self, db: AsyncSession, id: uuid.UUID) -> revisions.Fields | None:
        row = await db.get(Email, id)
        if row is None:
            return None
        aside: dict[str, Any] = {
            "version": row.version,
            "sent_to": row.sent_to,
            "post_id": str(row.post_id) if row.post_id else None,
            "created_at": row.created_at.isoformat(),
        }
        if row.status == "draft" and row.sent_to:
            aside |= await _had_it(db, id)
        return revisions.Fields(
            title=row.subject,
            live=False,  # the site shows no email: a sent one can't change at all
            values={
                "subject": row.subject,
                "preview": row.preview,
                "kind": row.kind,
                "body": row.body,
            },
            aside=aside,
            saved_at=row.updated_at,
        )

    async def words(self, db: AsyncSession, values: Mapping[str, Any]) -> Mapping[str, str]:
        kind = values.get("kind")
        return {"kind": KINDS[kind]} if kind in KINDS else {}

    async def put_back(
        self,
        db: AsyncSession,
        id: uuid.UUID,
        values: Mapping[str, Any],
        *,
        version: int,
        by: uuid.UUID,
    ) -> revisions.Restored:
        body = CampaignEmailChange(
            version=version, **{**values, "subject": _subject(values["subject"])}
        )
        saved = await service.change(db, id, body, by=by)
        return revisions.Restored(saved.version)

    async def make_again(
        self, db: AsyncSession, id: uuid.UUID, fields: revisions.Fields, *, by: uuid.UUID
    ) -> revisions.Restored:
        values, aside, now = fields.values, fields.aside, clock.now()
        post = uuid.UUID(aside["post_id"]) if aside.get("post_id") else None
        if post is not None and await db.scalar(select(Email.id).where(Email.post_id == post)):
            post = None  # the post has another email since: one each
        row = Email(
            id=id,
            # One more than an editor left open on it holds: its save is asked about, not taken.
            version=aside.get("version", 0) + 1,
            kind=values.get("kind", "newsletter"),
            subject=values["subject"],
            preview=values.get("preview", ""),
            body=values.get("body", ""),
            status="draft",
            sent_to=aside.get("sent_to", 0),
            post_id=post,
            created_by=by,
            created_at=_at(aside.get("created_at")) or now,
            updated_at=now,
        )
        db.add(row)
        await db.flush()
        await _skip_again(db, id, aside)
        return revisions.Restored(row.version)

    async def let_go(self, db: AsyncSession, id: uuid.UUID, fields: revisions.Fields) -> None:
        """Nothing: an email holds nothing of another's."""


async def _had_it(db: AsyncSession, email_id: uuid.UUID) -> dict[str, Any]:
    """The subscribers a half-sent email reached, and when the last of them had it."""
    rows = (
        await db.execute(
            select(Delivery.subscriber_id, Delivery.queued_at)
            .where(Delivery.email_id == email_id, Delivery.subscriber_id.is_not(None))
            .order_by(Delivery.id)
        )
    ).all()
    had = [(str(row.subscriber_id), row.queued_at) for row in rows if row.queued_at is not None]
    if not had:
        return {}
    return {"had_it": [each for each, _ in had], "had_at": max(at for _, at in had).isoformat()}


async def _skip_again(db: AsyncSession, email_id: uuid.UUID, aside: Mapping[str, Any]) -> None:
    """Those who had the email, but one off the list since, as its rows again: a send
    makes none for them (`service.start`)."""
    had = [uuid.UUID(each) for each in aside.get("had_it") or []]
    if not had:
        return
    await db.execute(
        insert(Delivery)
        .from_select(
            ["id", "email_id", "subscriber_id", "email_normal", "queued_at"],
            select(
                func.gen_random_uuid(),
                literal(email_id, type_=Delivery.email_id.type),
                Subscriber.id,
                Subscriber.email_normal,
                literal(_at(aside["had_at"]), type_=Delivery.queued_at.type),
            ).where(Subscriber.id.in_(had)),
        )
        .on_conflict_do_nothing(index_elements=[Delivery.email_id, Delivery.email_normal])
    )


REVISIONS: tuple[revisions.Source, ...] = (Emails(),)
