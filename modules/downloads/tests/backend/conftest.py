"""downloads' service tests: the harness's test app built once, so the modules'
emails, events, settings and grants are installed for the process as a
site's are, then downloads' service called on sessions of the migrated test
database. No test here touches a bucket: a link is signed only in the
contract suite, on moto's."""

from __future__ import annotations

import os
import uuid
from datetime import timedelta
from typing import Any

import pytest
from downloads.events import OrderPaid
from downloads.models import File

from kernel import Database, clock


@pytest.fixture(scope="session")
def installed(migrated_url: str) -> None:
    from harness.testing import build_test_app
    from kernel.config import reset_config

    before = os.environ.get("HARNESS_TEST_SUPPORT")
    os.environ["HARNESS_TEST_SUPPORT"] = "1"
    reset_config()
    try:
        build_test_app(migrated_url)
    finally:
        if before is None:
            os.environ.pop("HARNESS_TEST_SUPPORT", None)
        else:
            os.environ["HARNESS_TEST_SUPPORT"] = before
        reset_config()


#: The Rules every test here reads: as installed.
RULES = {"per_purchase": 5, "link_minutes": 5, "email_guests": True, "in_account": True}


@pytest.fixture(autouse=True)
async def default_rules(database: Database, installed: None) -> None:
    """The Rules set before each test: the contract suite shares the database and
    leaves whatever its last test saved (CodeRabbit on #221)."""
    from downloads import service

    staff = await an_account(database, f"rules-{uuid.uuid4().hex[:8]}@example.test")
    async with database.sessions() as db:
        read = await service.rules(db)
        await service.save_rules(db, version=read["version"], changes=dict(RULES), by=staff)
        await db.commit()


async def a_file(database: Database, title: str = "Night Drive (video)") -> uuid.UUID:
    """A file kept, as an upload leaves it: its id."""
    ident = uuid.uuid4()
    now = clock.now() - timedelta(minutes=1)
    async with database.sessions() as db:
        db.add(
            File(
                id=ident,
                key=f"downloads/{ident}/{uuid.uuid4().hex}",
                title=title,
                filename="night-drive.mp4",
                content_type="video/mp4",
                bytes=1024,
                version=1,
                created_at=now,
                updated_at=now,
            )
        )
        await db.commit()
    return ident


def paid(*files: uuid.UUID, email: str | None = None, **changes: Any) -> OrderPaid:
    """shop's `shop.order.paid`, as downloads reads it, delivering `files`."""
    return OrderPaid(
        order_id=changes.pop("order_id", uuid.uuid4()),
        number=changes.pop("number", 1001),
        user_id=changes.pop("user_id", None),
        email=email or f"buyer-{uuid.uuid4().hex[:8]}@example.test",
        name=changes.pop("name", "Ada Buyer"),
        lines=[
            {
                "line_id": str(uuid.uuid4()),
                "title": "Night Drive, Video",
                "quantity": 1,
                "delivers": [{"type": "downloads.file", "id": str(each)} for each in files],
            }
        ],
    )


async def an_account(database: Database, address: str, *, confirmed: bool = True) -> uuid.UUID:
    """An account at `address`, confirmed or not: its id."""
    from kernel.auth.models import User

    ident = uuid.uuid4()
    async with database.sessions() as db:
        db.add(
            User(
                id=ident,
                email=address,
                email_normal=address.lower(),
                email_verified_at=clock.now() if confirmed else None,
            )
        )
        await db.commit()
    return ident
