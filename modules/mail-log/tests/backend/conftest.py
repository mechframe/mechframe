"""The backend tests' own fixture: a site with mail-log and a made-up `shop` that
mails, a real worker, and a mailer that does as it's told (`Post`)."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Mapping
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest_asyncio
from fastapi import FastAPI
from mail_log.models import Mail
from sqlalchemy import select, text

from kernel import Database, clock, email
from kernel.app import create_app
from kernel.config import KernelConfig
from kernel.email import MailError, Template
from kernel.modules import InstalledModule, Manifest, load_module

MODULE = Path(__file__).resolve().parents[2]
RECEIPT = Template("Order $number", "Your order $number: $link\n", label="Order receipt")
CODE = Template("Your code", "Your code is $code\n", lasts=timedelta(minutes=10))
SKIPS = {"already": "It was already on the list."}


class Post(email.Mailer):
    """Sends nowhere, answering each message's id, or raises what it's given."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []
        self.refuses: MailError | None = None

    async def send(
        self,
        to: str,
        subject: str,
        text: str,
        html: str | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> str:
        if self.refuses is not None:
            raise self.refuses
        self.sent.append((to, text))
        return f"<{len(self.sent)}.{uuid.uuid4().hex}@site.test>"


@dataclass
class Site:
    app: FastAPI
    post: Post
    database: Database

    async def mail(self, to: str, *, kind: str = "shop.receipt", times: int = 1) -> None:
        """The shop queues `to` an email, or `times` of them, and nothing's sent yet."""
        async with self.database.sessions() as db:
            for _ in range(times):
                if kind == "shop.code":
                    await email.queue(db, kind, to, {"code": "481 516"})
                elif kind == "shop.receipt":
                    context = {"number": 7, "link": "https://site.test/orders/s3cret"}
                    await email.queue(db, kind, to, context)
                else:
                    await email.queue_message(db, to, "News", "What's new\n", kind=kind)
            await db.commit()

    async def work(self) -> None:
        await self.app.state.worker.run_due()

    async def rows(self, to: str | None = None) -> list[Mail]:
        """The log as it is, oldest first."""
        async with self.database.sessions() as db:
            query = select(Mail).order_by(Mail.asked_at, Mail.id)
            if to is not None:
                query = query.where(Mail.address_normal == to.lower())
            return list(await db.scalars(query))

    async def row(self, to: str) -> Mail:
        [found] = await self.rows(to)
        return found


def address(name: str = "reader") -> str:
    return f"{name}-{uuid.uuid4().hex[:10]}@example.org"


def refused(reason: str = "no_such_address", *, retry_after: float | None = None) -> MailError:
    """A refusal for good, or with `retry_after` one to be tried again then."""
    return MailError(
        "The provider said no.",
        retryable=retry_after is not None,
        retry_after=retry_after,
        reason=reason,
    )


def _manifest(ident: str) -> Manifest:
    return Manifest.from_dict(
        {"id": ident, "name": ident, "version": "0.1.0", "requires": {"modules": {}}}
    )


def make_app(url: str, mailer: Any) -> FastAPI:
    shop = InstalledModule(
        _manifest("shop"),
        emails={"shop.receipt": RECEIPT, "shop.code": CODE},
        email_skips=SKIPS,
    )
    config = KernelConfig(database_url=url, modules_cache_seconds=0)
    return create_app(
        modules=[shop, load_module(MODULE / "module.json")], config=config, mailer=mailer
    )


@pytest_asyncio.fixture(loop_scope="session")
async def site(migrated_url: str, database: Database) -> AsyncIterator[Site]:
    before = email._postbox
    post = Post()
    app = make_app(migrated_url, post)
    yield Site(app, post, database)
    await app.state.database.dispose()
    email._postbox = before
    clock.reset()
    async with database.sessions() as db:
        await db.execute(text("DELETE FROM kernel_setting WHERE module_id = 'mail-log'"))
        await db.commit()
