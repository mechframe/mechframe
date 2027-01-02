"""Export and erase (hook 7, decision 0052). downloads keeps, on each grant,
who bought a file: their account, address and name. Export lists a person's
grants, found by their account or their confirmed address; erase deletes
them, and the downloads with them (`dev plans/contracts/marketplace.md` §3).
The files are the site's and stay."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from downloads import service
from kernel import made_up, privacy

#: What a test copy makes of each column (hook 21): a grant's key is a link on the live site.
MADE_UP: made_up.MadeUp = {
    "downloads_file": made_up.kept("key", "title", "filename", "content_type"),
    "downloads_grant": {
        "email": made_up.EMAIL,
        "name": made_up.name_by("user_id", "email"),
        "key_hash": made_up.CODE,
        **made_up.kept("source"),
    },
    "downloads_forgotten": {"digest": made_up.CODE},
    "downloads_hold": made_up.kept("source"),
    "downloads_refund": made_up.kept("source"),
}


async def export_user_data(db: AsyncSession, subject: privacy.Subject) -> privacy.Exported:
    found = await service.theirs(db, subject.user_id, subject.email)
    return {
        "downloads": [
            {
                "file": title,
                "bought_at": grant.created_at.isoformat(),
                "order_number": grant.order_number,
                "name": grant.name,
                "email": grant.email,
                "downloads_used": grant.uses,
                "downloads_left": grant.uses_left,
                "last_download": grant.used_at.isoformat() if grant.used_at else None,
                "revoked": grant.revoked_at is not None,
            }
            for grant, title in found
        ]
    }


async def delete_user_data(db: AsyncSession, subject: privacy.Subject) -> None:
    await service.forget(db, subject.user_id, subject.email)
