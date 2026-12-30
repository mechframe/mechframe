"""The backend tests' own fixture: what an app with campaigns on gives the
service, for tests that call it without one. The kernel's audit log takes
campaigns' actions, and its versions and trash keep the emails; the settings are the defaults with a postal address (a
test changes `campaigns_settings` before the service reads them); the footer
names a test site; and mail goes to a capturing mailer, installed for the test
and put back after, with a watch that remembers what it hears (`heard`). The contract suite, which runs the app, never has it.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import audit, email, revisions


class Heard(email.Watch):
    """What the kernel tells a module that watches the site's mail (hook 14)."""

    def __init__(self) -> None:
        self.skips: list[tuple[str, str, str]] = []
        self.outcomes: list[tuple[str, str]] = []

    async def skipped(self, db: AsyncSession, kind: str, to: str, reason: str) -> None:
        self.skips.append((kind, to, reason))

    async def outcome(self, db: AsyncSession, message_id: str, state: email.Outcome) -> None:
        self.outcomes.append((message_id, state))


@pytest.fixture
def heard() -> Heard:
    return Heard()


@pytest.fixture
def campaigns_settings() -> dict[str, Any]:
    return {"postal_address": "P.O. Box 12\nBoston, MA 02101"}


@pytest.fixture(autouse=True)
def mailbox(
    monkeypatch: pytest.MonkeyPatch, campaigns_settings: dict[str, Any], heard: Heard
) -> Iterator[email.CapturingMailer]:
    from campaigns import emails, render, service
    from campaigns.revisions import REVISIONS
    from campaigns.schemas import Settings

    async def chosen(db: object) -> Settings:
        return Settings(**campaigns_settings)

    async def footer(db: object, cfg: Settings | None = None) -> render.Footer:
        cfg = cfg or Settings(**campaigns_settings)
        return render.Footer(
            render.footer_note(cfg.footer_note, "Test Site"), "Test Site", cfg.postal_address
        )

    monkeypatch.setattr(audit, "_owners", audit._owners | {"campaigns"})
    monkeypatch.setattr(revisions, "_sources", {"campaigns.email": REVISIONS[0]})
    monkeypatch.setattr(revisions, "_switches", None)
    monkeypatch.setattr(service, "current", chosen)
    monkeypatch.setattr(service, "footer", footer)
    before = email._postbox
    captured = email.CapturingMailer()
    email.install(
        captured,
        email.build_templates([("campaigns", emails.EMAILS)], {}),
        site_name="Test Site",
        site_url="https://site.test",
        skips={"campaigns": getattr(emails, "EMAIL_SKIPS", {})},
        watches=[("log", heard)],
    )
    yield captured
    email._postbox = before
