"""The backend tests' own fixture: a list, asked through the service as the routes ask it."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import pytest
import pytest_asyncio
from snag_list import service
from snag_list.schemas import AsText, Here, SnagChange, SnagNew, Snags, SnagView
from sqlalchemy import text

from kernel import Database, audit, clock

NEW: dict[str, Any] = {
    "words": "The cover is cut off at the bottom.",
    "path": "/music",
    "title": "Music",
    "selector": "#main > section:nth-of-type(2) > img",
    "thing": "picture",
    "says": "Catalyst",
    "at_x": 0.5,
    "at_y": 0.9,
    "width": 390,
    "height": 844,
    "theme": "machined-light",
}


@pytest.fixture(autouse=True)
def snag_list_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    """The audit log takes its actions, as an app with it on does (`audit.install`)."""
    monkeypatch.setattr(audit, "_owners", audit._owners | {"snag-list"})


At = Callable[[datetime], None]


@pytest.fixture
def at(monkeypatch: pytest.MonkeyPatch) -> At:
    """`at(moment)`: it's that moment from here on."""
    return lambda moment: monkeypatch.setattr(clock, "now", lambda: moment)


@dataclass
class List:
    database: Database
    by: uuid.UUID

    async def add(self, **more: Any) -> dict[str, Any]:
        async with self.database.sessions() as db:
            new = SnagNew.model_validate(NEW | more)
            made = await service.add(db, new, device="Safari on iPhone", by=self.by)
            await db.commit()
            found = await service.view(db, made)
        SnagView.model_validate(found)
        return found

    async def change(self, one: dict[str, Any], **more: Any) -> dict[str, Any]:
        body = SnagChange.model_validate(
            {key: one[key] for key in ("words", "state", "version")} | more
        )
        async with self.database.sessions() as db:
            row = await service.change(db, uuid.UUID(one["id"]), body, by=self.by)
            await db.commit()
            return await service.view(db, row)

    async def remove(self, one: dict[str, Any]) -> None:
        async with self.database.sessions() as db:
            await service.remove(db, uuid.UUID(one["id"]), by=self.by)
            await db.commit()

    async def page(self, state: Any = "fix", cursor: str | None = None) -> dict[str, Any]:
        async with self.database.sessions() as db:
            found = await service.page(db, state=state, cursor=cursor)
        Snags.model_validate(found)
        return found

    async def here(self, path: str) -> list[str]:
        async with self.database.sessions() as db:
            found = await service.here(db, path)
        Here.model_validate(found)
        return [each["words"] for each in found["items"]]

    async def text(self) -> dict[str, Any]:
        async with self.database.sessions() as db:
            found = await service.as_text(db)
        AsText.model_validate(found)
        return found

    async def says(self) -> list[tuple[str, str]]:
        """What the Dashboard says, and where it sends whoever reads it."""
        async with self.database.sessions() as db:
            return [(each.what, each.to) for each in await service.items(db)]

    async def tidy(self) -> None:
        async with self.database.sessions() as db:
            await service.tidy(db)
            await db.commit()


@pytest_asyncio.fixture(loop_scope="session")
async def snags(database: Database) -> AsyncIterator[List]:
    who = uuid.uuid4()
    async with database.sessions() as db:
        await db.execute(
            text(
                "INSERT INTO auth_user (id, email, email_normal, display_name, status) "
                "VALUES (:id, :email, :email, 'Ana', 'active')"
            ),
            {"id": who, "email": f"{who.hex}@site.test"},
        )
        await db.commit()
    yield List(database, who)
    async with database.sessions() as db:
        await db.execute(text("DELETE FROM auth_user WHERE id = :id"), {"id": who})
        await db.commit()
