"""What downloads opens (hook 9, decision 0052; `dev plans/contracts/entitlements.md`).

`downloads.file`: a purchase's grant, not revoked, opens its file for the
account that bought it, and for an account whose confirmed address bought it
(a guest's purchase): `kernel.entitlements` gives a source the address only
once it's confirmed, so whoever registers it first can't. Used up or not: a
grant is a check, never a spend; the link's route spends a use (reason
`purchase`) and answers 409 `downloads.used_up` there. An owner and staff
holding `downloads.file.manage` pass without a grant and spend none, and so
would another module's grant of the kind (memberships, later).
"""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from downloads import service
from kernel import entitlements


class Purchases(entitlements.Source):
    kind = service.TYPE

    async def grant(
        self, db: AsyncSession, subject: entitlements.Subject, resource_id: str
    ) -> entitlements.Grant | None:
        try:
            file_id = uuid.UUID(resource_id)
        except ValueError:
            return None
        if await service.holds(db, subject, file_id):
            return entitlements.Grant(service.PURCHASE)
        return None


GRANTS: tuple[entitlements.Source, ...] = (Purchases(),)
