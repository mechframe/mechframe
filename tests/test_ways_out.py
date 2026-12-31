"""Every way out of the site's mail, on a whole site (decision 0159; contract
`dev plans/contracts/ways-out.md`): the whole list of what stays open while a
module is off, and each one working with its module switched off."""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest
import pytest_asyncio
from campaigns import service as newsletter
from campaigns.models import SetAside, Subscriber
from comments import service as comments
from comments.models import Comment, Guest
from fastapi import FastAPI
from mail_log import service as mail_log
from review_requests import render
from review_requests import service as reviews
from review_requests.emails import ASK
from review_requests.models import ReviewRequest, Stopped
from sqlalchemy import func, select

from kernel import clock, crypto, email, settings
from kernel.access import ways_out

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://mechframe.test"

#: Every route that answers while its module is off. Add one only for a person's own
#: way out of the site's emails.
ROUTES = {
    "GET /api/campaigns/unsubscribe",
    "POST /api/campaigns/unsubscribe",
    "POST /api/comments/unsubscribe",
    "POST /api/comments/webhooks/unsubscribe",
    "GET /api/review-requests/stop",
    "POST /api/review-requests/stop",
    "POST /api/review-requests/webhooks/stop",
}
#: And every page.
PAGES = {
    "campaigns": ["/newsletter/unsubscribe"],
    "comments": ["/comments/unsubscribe"],
    "review-requests": ["/review-requests/stop"],
}


@pytest_asyncio.fixture(loop_scope="session")
async def site(migrated_url: str) -> AsyncIterator[FastAPI]:
    from harness.testing import build_test_app

    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("HARNESS_TEST_SUPPORT", "1")
        patch.setenv("MODULES_CACHE_SECONDS", "0")
        app = build_test_app(migrated_url)
    async with app.router.lifespan_context(app):
        await _sending(app, True)
        yield app
        await _sending(app, False)
        async with app.state.database.sessions() as db:
            for module_id in PAGES:
                await app.state.modules.set_enabled(db, module_id, True)


async def _sending(site: FastAPI, on: bool) -> None:
    """Review requests' own switch, which starts off and holds even what's queued."""
    async with site.state.database.sessions() as db:
        form = await settings.form(db, "review-requests")
        await settings.save(db, "review-requests", {"on": on}, version=form["version"], via="test")


async def _off(site: FastAPI, module_id: str) -> None:
    async with site.state.database.sessions() as db:
        await site.state.modules.set_enabled(db, module_id, False)


def _stranger(site: FastAPI, **headers: str) -> httpx.AsyncClient:
    """Somebody with an email and no account: a mail client sends no Origin."""
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=site), base_url=SITE, headers=headers
    )


def _address(name: str) -> str:
    return f"{name}-{uuid.uuid4().hex[:10]}@example.org"


@pytest.mark.db
async def test_these_are_every_route_that_answers_while_its_module_is_off(site: FastAPI) -> None:
    assert {
        f"{method} {path}" for route, path in ways_out(site.routes) for method in route.methods
    } == ROUTES


def test_these_are_every_page_that_opens_while_its_module_is_off() -> None:
    """In module.json, which the server reads, and in module.web.ts, which the app does."""
    given: dict[str, list[str]] = {}
    drawn: dict[str, list[str]] = {}
    for found in sorted((ROOT / "modules").glob("*/module.json")):
        manifest = json.loads(found.read_text("utf-8"))
        if manifest["routes"].get("while_off"):
            given[manifest["id"]] = manifest["routes"]["while_off"]
        binding = found.parent / "web" / "module.web.ts"
        if binding.is_file():
            routes = re.findall(
                r'path: "([^"]+)", lazy: [^}]*whileOff: true', binding.read_text("utf-8")
            )
            if routes:
                drawn[manifest["id"]] = routes
    assert given == PAGES
    assert drawn == PAGES


async def _subscriber(db: Any, address: str) -> str:
    token = "n" + uuid.uuid4().hex * 2
    db.add(
        Subscriber(
            email=address,
            email_normal=address,
            source="form",
            status="subscribed",
            token_hash=newsletter._hash(token),
            token_sealed=crypto.seal(token),
            confirmed_at=clock.now(),
            created_at=clock.now(),
        )
    )
    return token


async def _guest(db: Any, address: str) -> str:
    token = "g" + uuid.uuid4().hex * 2
    guest = Guest(
        email=address,
        email_normal=address,
        confirmed_at=clock.now(),
        token_hash=comments._hash(token),
        token_sealed=crypto.seal(token),
    )
    db.add(guest)
    await db.flush()
    db.add(
        Comment(
            target_type="blog.post",
            target_id=uuid.uuid4(),
            guest_id=guest.id,
            guest_name="Ana",
            body="Hi",
            html="<p>Hi</p>",
            status="approved",
            email_replies=True,
            created_at=clock.now(),
        )
    )
    return token


async def _customer(db: Any, address: str) -> str:
    row = ReviewRequest(
        name="Sam",
        email=address,
        email_normal=address,
        done_on=reviews.today(),
        due_on=reviews.today(),
        state="asked",
        asked_at=clock.now(),
        created_at=clock.now(),
        updated_at=clock.now(),
    )
    db.add(row)
    await db.flush()
    return render.token(row.id)


async def _left(db: Any, module_id: str, address: str) -> bool:
    if module_id == "campaigns":
        return bool(await db.get(SetAside, address))
    if module_id == "comments":
        still = select(func.count()).select_from(Comment).join(Guest)
        still = still.where(Guest.email_normal == address, Comment.email_replies)
        return not await db.scalar(still)
    return bool(await db.scalar(select(Stopped.id).where(Stopped.email_normal == address)))


MADE = {"campaigns": _subscriber, "comments": _guest, "review-requests": _customer}
ONE_CLICK = {
    "campaigns": "/api/campaigns/unsubscribe",
    "comments": "/api/comments/webhooks/unsubscribe",
    "review-requests": "/api/review-requests/webhooks/stop",
}
KINDS = {
    "campaigns": "campaigns.newsletter",
    "comments": "comments.guest_reply",
    "review-requests": ASK,
}
#: One of each module's open addresses that a switch does close.
CLOSED = {
    "campaigns": ("/api/campaigns/confirm", "/newsletter/confirm"),
    "comments": ("/api/comments/guests/confirm", "/comments/confirm"),
    "review-requests": ("/api/review-requests/admin/held/ask", "/review-requests"),
}


@pytest.mark.db
@pytest.mark.parametrize("module_id", sorted(PAGES))
async def test_the_way_out_works_with_its_module_switched_off(
    site: FastAPI, module_id: str
) -> None:
    address = _address(module_id)
    async with site.state.database.sessions() as db:
        token = await MADE[module_id](db, address)
        await db.commit()
        assert not await _left(db, module_id, address)
    await _off(site, module_id)
    api, page = CLOSED[module_id]
    async with _stranger(site) as mail_client:
        # RFC 8058's own request: a form body, no Origin, nobody signed in.
        pressed = await mail_client.post(
            ONE_CLICK[module_id],
            params={"token": token},
            content="List-Unsubscribe=One-Click",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        opened = await mail_client.get(PAGES[module_id][0], params={"token": token})
        shut = await mail_client.get(page)
    async with _stranger(site, Origin=SITE) as visitor:
        refused = await visitor.post(api, json={"token": token})
    assert pressed.status_code in (200, 204), pressed.text
    assert opened.status_code == 200
    assert "noindex" in opened.text
    assert (shut.status_code, refused.status_code) == (404, 404)
    async with site.state.database.sessions() as db:
        assert await _left(db, module_id, address)


@pytest.mark.db
@pytest.mark.parametrize("module_id", sorted(PAGES))
async def test_an_email_already_queued_never_reaches_someone_who_left(
    site: FastAPI, module_id: str
) -> None:
    """Two are queued; one person leaves before the worker gets to them."""
    leaves, stays = _address("leaves"), _address("stays")
    async with site.state.database.sessions() as db:
        token = await MADE[module_id](db, leaves)
        await MADE[module_id](db, stays)
        for to in (leaves, stays):
            await email.queue_message(db, to, "Hello", "Words\n", kind=KINDS[module_id])
        await db.commit()
    async with _stranger(site) as mail_client:
        await mail_client.post(ONE_CLICK[module_id], params={"token": token})
    await site.state.worker.run_due()
    mailer = site.state.mailer.inner
    assert [len(mailer.to(to)) for to in (leaves, stays)] == [0, 1]
    async with site.state.database.sessions() as db:
        kind = KINDS[module_id]  # the log leaves newsletters out until they're asked for
        logged = await mail_log.mails(db, q=leaves, kind=kind, state=None, cursor=None)
    [row] = logged["items"]
    assert row["state"] == "skipped"
    assert row["why"] in {
        "This address unsubscribed from the newsletter, or was taken off its list.",
        "They stopped emails about replies.",
        "This address is on the don't-ask list.",
    }


@pytest.mark.db
async def test_a_stop_pressed_in_the_queue_leaves_no_problem_on_the_request(site: FastAPI) -> None:
    address = _address("sam")
    async with site.state.database.sessions() as db:
        await MADE["review-requests"](db, address)
        await email.queue_message(db, address, "How did we do?", "Words\n", kind=ASK)
        await reviews.stop(db, address, "asked")
        await db.commit()
    await site.state.worker.run_due()
    async with site.state.database.sessions() as db:
        row = await db.scalar(select(ReviewRequest).where(ReviewRequest.email_normal == address))
        assert (row.state, row.problem) == ("stopped", None)


@pytest.mark.db
async def test_switching_review_requests_off_stops_the_ones_already_queued(site: FastAPI) -> None:
    """Off means nobody is emailed: the one on its way isn't, and is there to ask later."""
    address = _address("sam")
    async with site.state.database.sessions() as db:
        await MADE["review-requests"](db, address)
        await email.queue_message(db, address, "How did we do?", "Words\n", kind=ASK)
        await db.commit()
    await _sending(site, False)
    await site.state.worker.run_due()
    assert site.state.mailer.inner.to(address) == []
    async with site.state.database.sessions() as db:
        row = await db.scalar(select(ReviewRequest).where(ReviewRequest.email_normal == address))
        assert (row.state, row.asked_at, row.problem) == ("held", None, None)
        logged = await mail_log.mails(db, q=address, kind=ASK, state=None, cursor=None)
    assert [(each["state"], each["why"]) for each in logged["items"]] == [
        ("skipped", "Review requests were switched off before it went.")
    ]
