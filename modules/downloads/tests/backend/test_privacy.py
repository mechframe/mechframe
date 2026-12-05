"""downloads' export and erase (hook 7, decision 0088): a person's purchases
are found by their account and by their address, whatever its case; erasing
deletes theirs in the caller's transaction and no one else's."""

from __future__ import annotations

import uuid

import pytest
from downloads import privacy as downloads_privacy
from downloads import service
from downloads.models import Grant
from sqlalchemy import select

from kernel import Database, privacy

from .conftest import a_file, paid

pytestmark = pytest.mark.db


async def test_a_person_s_purchases_are_exported_then_erased_and_no_one_else_s(
    database: Database, installed: None
) -> None:
    file_id = await a_file(database, "Night Drive (video)")
    mine = f"erased-{uuid.uuid4().hex[:8]}@example.test"
    theirs = f"kept-{uuid.uuid4().hex[:8]}@example.test"
    async with database.sessions() as db:
        await service.deliver(db, paid(file_id, email=mine, number=1201, name="Ada Buyer"))
        await service.deliver(db, paid(file_id, email=theirs, number=1202))
        await db.commit()

    subject = privacy.Subject(uuid.uuid4(), mine.upper())
    async with database.sessions() as db:
        exported = await downloads_privacy.export_user_data(db, subject)
        await downloads_privacy.delete_user_data(db, subject)
        await db.commit()

    (bought,) = exported["downloads"]
    assert bought["file"] == "Night Drive (video)"
    assert (bought["email"], bought["name"], bought["order_number"]) == (mine, "Ada Buyer", 1201)
    assert (bought["downloads_used"], bought["downloads_left"], bought["revoked"]) == (0, 5, False)
    async with database.sessions() as db:
        left = (await db.scalars(select(Grant.email).where(Grant.file_id == file_id))).all()
    assert left == [theirs]
