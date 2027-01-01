"""What the checkout's rehearsal (`shop.rehearsals`) makes of a shop with nothing to
sell. The rest is over HTTP, in the contract suite."""

from __future__ import annotations

from typing import Any, cast

import pytest
from payments import public as payments
from shop import rehearsals
from shop.models import Variant
from sqlalchemy import update

from kernel import Database, rehearsal

from .conftest import painting

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("installed")]


async def test_nothing_in_stock_is_no_fault(
    database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def open_(db: Any) -> bool:
        return True

    monkeypatch.setattr(payments, "is_open", open_)
    await painting(database)
    async with database.sessions() as db:
        await db.execute(update(Variant).values(stock=Variant.held))
        with pytest.raises(rehearsal.NotNow, match="in stock"):
            await rehearsals._checkout(db, cast(Any, None))
        await db.rollback()
