"""The harness probe's erase (hook 7) takes the ways in held for a person (hook 9) with
their notes, by account and by address, and leaves everyone else's (CodeRabbit on #200)."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from harness import probe
from kernel import privacy


async def test_erase_removes_a_persons_grants_by_account_and_address_and_no_one_elses(
    db: AsyncSession,
) -> None:
    connection = await db.connection()
    await connection.run_sync(probe.TABLES.create_all)  # the probe's tables, as its app makes them
    thing = f"erase-{uuid.uuid4().hex[:10]}"
    person, other = uuid.uuid4(), uuid.uuid4()
    address = f"{uuid.uuid4().hex[:8]}@site.test"
    rows = [
        probe.ProbeGrant(thing=thing, user_id=person),
        probe.ProbeGrant(thing=thing, email=address),
        probe.ProbeGrant(thing=thing, user_id=other),
        probe.ProbeGrant(thing=thing, email=f"else-{address}"),
    ]
    db.add_all(rows)
    await db.flush()
    subject = privacy.Subject(person, address.upper())

    exported = await probe.export_user_data(db, subject)
    assert sorted(item["by"] for item in exported["grants"]) == ["account", "address"]

    await probe.delete_user_data(db, subject)
    left = await db.scalars(select(probe.ProbeGrant).where(probe.ProbeGrant.thing == thing))
    assert sorted((grant.user_id is not None, grant.email or "") for grant in left) == [
        (False, f"else-{address}"),
        (True, ""),
    ]
    await db.rollback()
