"""What licensing opens (hook 9, decision 0052): `licensing.license`, for the
account that bought it, or whose confirmed address did, while it stands, on
hold or not: the link's route refuses one on hold (409 `licensing.held`). Staff
holding `licensing.license.read` and owners pass without one."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import entitlements
from licensing import sales


class Licenses(entitlements.Source):
    kind = sales.TYPE

    async def grant(
        self, db: AsyncSession, subject: entitlements.Subject, resource_id: str
    ) -> entitlements.Grant | None:
        try:
            license_id = uuid.UUID(resource_id)
        except ValueError:
            return None
        if await sales.holds(db, subject, license_id):
            return entitlements.Grant(sales.PURCHASE)
        return None


GRANTS: tuple[entitlements.Source, ...] = (Licenses(),)
