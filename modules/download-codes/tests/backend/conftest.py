"""The service's tests: the harness's test app built once, so every module's settings,
references and audit are installed for the process as a site's are, then the service called
on sessions of the migrated database, each call a request of its own."""

from __future__ import annotations

import os
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import pytest
import pytest_asyncio
from download_codes import service
from download_codes.schemas import BatchChange, BatchNew, BatchView, Opened
from downloads.models import File

from kernel import Database, Problem, clock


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


@dataclass
class Desk:
    """Staff, and whoever has a card: every call is its own transaction."""

    database: Database
    staff: uuid.UUID

    async def run[T](self, call: Callable[..., Awaitable[T]], *args: Any, **named: Any) -> T:
        async with self.database.sessions() as db:
            found = await call(db, *args, **named)
            await db.commit()
        return found

    async def refused(self, call: Callable[..., Awaitable[Any]], *args: Any, **named: Any) -> str:
        """The code of what it was refused with; nothing it did is kept."""
        async with self.database.sessions() as db:
            with pytest.raises(Problem) as caught:
                await call(db, *args, **named)
        return caught.value.code

    async def file(self, title: str = "Night Drive (WAV)") -> uuid.UUID:
        """A file downloads has, as an upload leaves it."""
        ident, now = uuid.uuid4(), clock.now() - timedelta(minutes=1)
        async with self.database.sessions() as db:
            db.add(
                File(
                    id=ident,
                    key=f"downloads/{ident}/{uuid.uuid4().hex}",
                    title=title,
                    filename="night-drive.wav",
                    content_type="audio/wav",
                    bytes=1024,
                    version=1,
                    created_at=now,
                    updated_at=now,
                )
            )
            await db.commit()
        return ident

    async def account(self) -> uuid.UUID:
        from kernel.auth.models import User

        ident, address = uuid.uuid4(), f"codes-{uuid.uuid4().hex[:10]}@site.test"
        async with self.database.sessions() as db:
            db.add(User(id=ident, email=address, email_normal=address))
            await db.commit()
        return ident

    async def make(self, *files: uuid.UUID, **changes: Any) -> dict[str, Any]:
        """A batch as its route answers it."""
        body = {
            "name": "Tour CD",
            "note": "",
            "files": [str(each) for each in files or [await self.file()]],
            "shared": False,
            "count": 1,
            "uses": 5,
            "ends_at": None,
            **changes,
        }
        batch_id = await self.run(service.make, BatchNew.model_validate(body), by=self.staff)
        return await self.view(batch_id)

    async def view(self, batch_id: uuid.UUID | str) -> dict[str, Any]:
        found = await self.run(service.view, uuid.UUID(str(batch_id)))
        # As the route answers it: every key named, none missing.
        assert BatchView.model_validate(found).model_dump() == found
        return found

    async def change(self, batch: dict[str, Any], **changes: Any) -> dict[str, Any]:
        await self.run(service.change, *self.changing(batch, **changes), by=self.staff)
        return await self.view(batch["id"])

    def changing(self, batch: dict[str, Any], **changes: Any) -> tuple[uuid.UUID, BatchChange]:
        body = {
            "version": batch["version"],
            "name": batch["name"],
            "note": batch["note"],
            "files": [each["id"] for each in batch["files"]],
            "count": batch["count"] if batch["shared"] else None,
            "uses": batch["uses"],
            "ends_at": batch["ends_at"],
            **changes,
        }
        return uuid.UUID(batch["id"]), BatchChange.model_validate(body)

    async def codes(self, batch: dict[str, Any]) -> list[str]:
        """Every code of it, as the print shop's list has them."""
        made = await self.run(service.listed, uuid.UUID(batch["id"]), by=self.staff)
        return [line.split(",")[0] for line in made.splitlines()[1:]]

    async def open(
        self, code: str, *, key: str | None = None, user: uuid.UUID | None = None
    ) -> dict[str, Any]:
        found = await self.run(service.open_code, code, key, user)
        assert Opened.model_validate(found).model_dump() == found
        return found


@pytest_asyncio.fixture(loop_scope="session")
async def desk(database: Database, installed: None) -> Desk:
    made = Desk(database, uuid.uuid4())
    made.staff = await made.account()
    return made


class Later:
    """The time a test says it is."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._patch = monkeypatch

    def go(self, by: timedelta) -> datetime:
        at = clock.now() + by
        self._patch.setattr(clock, "now", lambda: at)
        return at


@pytest.fixture
def later(monkeypatch: pytest.MonkeyPatch) -> Later:
    return Later(monkeypatch)
