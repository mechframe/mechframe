"""The backend tests' own: `Desk`, which hears of errors as the kernel hands them over, and
reads the list as a route answers it."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import pytest_asyncio
from error_desk import service
from error_desk.page_errors import HEAR
from error_desk.schemas import FaultOpened, Faults, FaultState, FaultsText

from kernel import Database, clock
from kernel.app import create_app
from kernel.config import KernelConfig
from kernel.modules import load_module
from kernel.page_errors import PageError, Place

MODULE = Path(__file__).resolve().parents[2]
NOBODY = uuid.UUID(int=1)

CART: Final = Place(
    "src/modules/shop/web/Cart.tsx", 88, 14, "return cart.lines.length;", own=True, mapped=True
)
LIBRARY: Final = Place("node_modules/react-dom/index.js", 12, 3, own=False, mapped=True)


def broke(**more: Any) -> PageError:
    """An error as the kernel gives it, in Chrome's words unless told otherwise."""
    place = more.pop("place", CART)
    given: dict[str, Any] = {
        "saw": "nothing",
        "name": "TypeError",
        "message": "Cannot read properties of undefined (reading 'length')",
        "part": "",
        "page": "/cart",
        "device": "Chrome 141 on Android",
        "build": "index-one.js",
        "at": clock.now(),
        "place": place,
        "frames": (place, LIBRARY) if place is not None else (),
    }
    return PageError(**{**given, **more})


@dataclass
class Desk:
    database: Database

    async def hear(self, **more: Any) -> None:
        async with self.database.sessions() as db:
            await HEAR(db, broke(**more))
            await db.commit()

    async def listed(self, state: FaultState = "open") -> list[dict[str, Any]]:
        return list((await self.page(state))["items"])

    async def page(self, state: FaultState = "open", cursor: str | None = None) -> dict[str, Any]:
        async with self.database.sessions() as db:
            found = await service.page(db, state=state, cursor=cursor)
        Faults.model_validate(found)
        return found

    async def only(self, state: FaultState = "open") -> dict[str, Any]:
        """The one there is, all of it."""
        (found,) = await self.listed(state)
        return await self.one(found["id"])

    async def one(self, ident: str) -> dict[str, Any]:
        async with self.database.sessions() as db:
            found = await service.one(db, uuid.UUID(ident))
        # As the route answers it: every key named, none missing.
        assert set(FaultOpened.model_validate(found).model_dump()) == set(found)
        return found

    async def move(self, ident: str, state: FaultState) -> None:
        async with self.database.sessions() as db:
            await service.move(db, uuid.UUID(ident), state, by=NOBODY)
            await db.commit()

    async def tidy(self) -> None:
        async with self.database.sessions() as db:
            await service.tidy(db)
            await db.commit()

    async def text(self) -> dict[str, Any]:
        async with self.database.sessions() as db:
            found = await service.as_text(db)
        FaultsText.model_validate(found)
        return found

    async def card(self) -> tuple[str, str, str] | None:
        """The Dashboard's: its tone, what it says and why."""
        async with self.database.sessions() as db:
            items = await service.items(db)
        return (items[0].tone, items[0].what, items[0].why) if items else None


@pytest_asyncio.fixture(loop_scope="session")
async def desk(database: Database, migrated_url: str) -> AsyncIterator[Desk]:
    config = KernelConfig(
        database_url=migrated_url,
        site_name="The shop",
        site_url="https://shop.example",
        secret_key="s" * 40,
        debug=True,
        jobs_in_web=False,
        modules="error-desk",
    )
    app = create_app(modules=[load_module(MODULE / "module.json")], config=config)
    async with app.router.lifespan_context(app):
        yield Desk(database)
    clock.reset()
