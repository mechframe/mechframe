"""The backend tests' own fixtures: what an app with review-requests on gives
the service, for tests that call it without one. The settings are in
`chosen`, filled in and switched on (a test changes them before the service
reads them), the site has a name, mail goes to a capturing mailer that's put
back after, and the clock stands at noon in the day's sending hours.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import audit, clock, email, server_copy

GOOGLE = "https://g.page/r/CabcDEF/review"


class Heard(email.Watch):
    """What the kernel tells a module that watches the site's mail (hook 14)."""

    def __init__(self) -> None:
        self.skips: list[tuple[str, str, str]] = []

    async def skipped(self, db: AsyncSession, kind: str, to: str, reason: str) -> None:
        self.skips.append((kind, to, reason))


@dataclass
class Queued:
    """Every email the module handed to the kernel, in order."""

    messages: list[dict[str, Any]] = field(default_factory=list)

    def to(self, address: str) -> list[dict[str, Any]]:
        return [each for each in self.messages if each["to"] == address]


class At:
    """The test's own clock: `now` moves only when a test moves it."""

    def __init__(self) -> None:
        self.now = datetime(2027, 3, 10, 17, 0, tzinfo=UTC)

    def forward(self, **by: float) -> None:
        self.now += timedelta(**by)


@pytest.fixture(autouse=True)
def at(monkeypatch: pytest.MonkeyPatch) -> At:
    found = At()
    monkeypatch.setattr(clock, "now", lambda: found.now)
    return found


@pytest.fixture
def heard() -> Heard:
    return Heard()


@pytest.fixture
def chosen() -> dict[str, Any]:
    return {
        "on": True,
        "google_link": GOOGLE,
        "postal_address": "P.O. Box 12\nBoston, MA 02101",
        "send_hour": 15,
    }


@pytest.fixture(autouse=True)
def mailbox(
    monkeypatch: pytest.MonkeyPatch, chosen: dict[str, Any], heard: Heard
) -> Iterator[email.CapturingMailer]:
    from review_requests import emails, service
    from review_requests.schemas import Settings

    async def current(db: object) -> Settings:
        return Settings(**chosen)

    async def identity(db: object) -> server_copy.Identity:
        return server_copy.Identity(name="Bright & Co", url="https://site.test")

    monkeypatch.setattr(audit, "_owners", audit._owners | {"review-requests"})
    monkeypatch.setattr(service, "current", current)
    monkeypatch.setattr(server_copy, "identity", identity)
    before = email._postbox
    captured = email.CapturingMailer()
    email.install(
        captured,
        email.build_templates([("review-requests", emails.EMAILS)], {}),
        site_name="Bright & Co",
        site_url="https://site.test",
        skips={"review-requests": emails.EMAIL_SKIPS},
        watches=[("log", heard)],
    )
    yield captured
    email._postbox = before


@pytest.fixture(autouse=True)
def queued(monkeypatch: pytest.MonkeyPatch) -> Queued:
    found = Queued()

    async def record(
        db: AsyncSession,
        to: str,
        subject: str,
        text: str,
        html: str | None = None,
        headers: dict[str, str] | None = None,
        *,
        kind: str | None = None,
    ) -> None:
        email.check(to, subject, text, html, headers)
        found.messages.append(
            {
                "to": to,
                "subject": subject,
                "text": text,
                "html": html or "",
                "headers": dict(headers or {}),
                "kind": kind,
            }
        )

    monkeypatch.setattr(email, "queue_message", record)
    return found


@pytest_asyncio.fixture(loop_scope="session")
async def nobody(db: AsyncSession) -> None:
    """Nobody to ask and an empty don't-ask list."""
    from review_requests.models import ReviewRequest, Stopped

    await db.execute(delete(ReviewRequest))
    await db.execute(delete(Stopped))
    await db.commit()
