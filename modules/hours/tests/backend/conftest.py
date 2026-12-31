"""The backend tests' own fixture: a small site, `Site`, with hours alone on it, at a
time a test picks. It begins at 10 AM on Monday, January 7, 2030 in New York."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
import pytest_asyncio
from hours import service
from hours.schemas import DaySave, HoursAdmin, HoursSave, HoursView

from kernel import Database, clock
from kernel.app import create_app
from kernel.config import KernelConfig
from kernel.modules import load_module

MODULE = Path(__file__).resolve().parents[2]
URL = "https://studio.example"
ZONE = "America/New_York"
NY = ZoneInfo(ZONE)


def day(*stretches: str) -> list[dict[str, str]]:
    """ "09:00-17:00" as it's sent."""
    return [dict(zip(("opens", "closes"), each.split("-"), strict=True)) for each in stretches]


#: Monday to Friday 9 to 5, Saturday 6 PM to 2 AM, closed on Sunday.
WEEK = [*[day("09:00-17:00")] * 5, day("18:00-02:00"), []]


@dataclass
class Site:
    database: Database
    http: httpx.AsyncClient
    at: datetime = datetime(2030, 1, 7, 10, 0, tzinfo=NY)

    def on(self, month: int, day_of: int, hour: int = 10, minute: int = 0) -> None:
        self.at = datetime(2030, month, day_of, hour, minute, tzinfo=NY)

    async def view(self) -> dict[str, Any]:
        async with self.database.sessions() as db:
            found = await service.view(db)
        # As the route answers it: every key named, none missing.
        assert HoursAdmin.model_validate(found).model_dump() == found
        return found

    async def shown(self) -> dict[str, Any]:
        async with self.database.sessions() as db:
            found = await service.shown(db)
        assert HoursView.model_validate(found).model_dump() == found
        return found

    async def save(self, version: int | None = None, **parts: Any) -> None:
        async with self.database.sessions() as db:
            if version is None:
                version = (await service.view(db))["version"]
            body = HoursSave.model_validate({"version": version, **parts})
            await service.save(db, body, by=None)
            await db.commit()

    async def add(self, first: str, last: str | None = None, **more: Any) -> None:
        body = {"first": first, "last": last or first, "kind": "closed", **more}
        async with self.database.sessions() as db:
            await service.add_day(db, DaySave.model_validate(body), by=None)
            await db.commit()

    async def switch(self, on: str, closed: bool = True, note: str = "") -> None:
        async with self.database.sessions() as db:
            await service.close_today(
                db, datetime.fromisoformat(on).date(), closed=closed, note=note, by=None
            )
            await db.commit()


@pytest_asyncio.fixture(loop_scope="session")
async def site(
    database: Database, migrated_url: str, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[Site]:
    config = KernelConfig(
        database_url=migrated_url,
        site_name="Example Studio",
        site_url=URL,
        secret_key="s" * 40,
        debug=True,
        jobs_in_web=False,
        modules="hours",
    )
    app = create_app(modules=[load_module(MODULE / "module.json")], config=config)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url=URL) as http:
            held = Site(database, http)
            monkeypatch.setattr(clock, "now", lambda: held.at)
            yield held
