"""Dashboard cards (hook 8, decision 0052), none of which names a person:

- `mail-log.not_set_up`, a danger, while the site has no mail set up and that
  stopped an email;
- `mail-log.failing`, a danger, while the last three emails it tried all failed,
  leaving out the ones refused for the address alone, since the mail server
  answered for those, and the ones a restore held;
- `mail-log.bounced`, a warning, while 3 or more came back in the last 7 days,
  newsletters aside, which have a page of their own.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from kernel import attention
from mail_log import service


async def _attention(db: AsyncSession, user: Any) -> list[attention.Item]:
    return await service.items(db)


ATTENTION = _attention
SETUP: tuple[Any, ...] = ()
