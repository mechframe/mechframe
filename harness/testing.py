"""The harness's test support: HTTP routes the contract suite drives.

Mounted only when HARNESS_TEST_SUPPORT=1, and only by the harness: a site
never has these routes (docs/contracts/auth-api.md, "The harness's test
support"). They let a suite written against HTTP alone reset counts, read
captured mail, move the clock and make accounts, so the same suite can test
a TypeScript port.

The harness's sign-up mode is open, and its breach lookup is a fake that
answers Have I Been Pwned's range API from `app.state.breached`, so the suite
never goes online and the real lookup's parsing still runs.

Built: reset, clock, routes, breached (the fake breach lookup's list), mail (what
the app's mailer was handed, kept by a `CapturingMailer` behind the same
checks a site's adapter gets, read after the due jobs have run, since mail
goes out through the jobs queue), jobs/run (every due job, now), jobs (a job
queued now: the probe modules', `harness.probe`, which only the test support
mounts), users (accounts made without judging their passwords) and seed (the
modules' seed data, `kernel.seed`, hook 4) and ai (the fake Anthropic's
answers and the requests it was sent, `harness.fake_anthropic`, decision
0058) and buffer (the fake Buffer's trouble and the posts it made,
`harness.fake_buffer`, decision 0067) and youtube (the fake YouTube's titles
and the lookups it was sent, `harness.fake_youtube`, decision 0073) and stripe
(the fake Stripe's sessions, what happens on Stripe's side, its signed notices
posted to the site's webhook, and its hosted page, `harness.stripe_fake`,
decision 0086) and oauth (the fake `test` provider's codes made beforehand and its
authorize page, `harness.oauth_fake`, decision 0095) and delete-hooks (the
accounts the probe module's erasure took, `harness.probe.DELETED`, decision
0096) and restored (what a restore runs before the site starts,
`kernel.recovery`, hook 13, decision 0126) and watched (what the probe module heard
of each email, `harness.probe.HEARD_MAIL`, hook 14, decision 0128) and outside (what
other sites answer and what they were asked, `harness.fake_outside`, decision 0150).
"""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import datetime, timedelta
from typing import Any, Literal

import httpx
import pyotp
from fastapi import APIRouter, Depends, FastAPI, Form, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.routing import APIRoute, iter_route_contexts
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from harness import probe
from harness.fake_anthropic import FakeAnthropic
from harness.fake_buffer import FakeBuffer
from harness.fake_outside import FakeOutside, Says
from harness.fake_youtube import FakeYouTube
from harness.oauth_fake import FakeOAuth
from harness.registry import discover
from harness.stripe_fake import FakeStripe
from kernel import ai, clock, create_app, crypto, jobs, outside, recovery, seed, storage
from kernel.access import needs_step_up, public, undeclared
from kernel.auth import oauth
from kernel.auth.accounts import normal_email
from kernel.auth.models import Role, Totp, User, UserRole
from kernel.auth.passwords import normal
from kernel.config import KernelConfig
from kernel.email import SEND_MAIL, CapturingMailer
from kernel.errors import Problem
from kernel.models import Job
from kernel.ratelimit import RateLimiter

router = APIRouter(dependencies=[Depends(public)])


class Advance(BaseModel):
    advance: float = Field(gt=0)


class Breached(BaseModel):
    passwords: list[str]


class Reset(BaseModel):
    #: Also delete every account (and, by cascade, its sessions, factors and
    #: roles), for a test whose precondition is "no one else", such as the
    #: last owner. The suite's other tests keep theirs: they make their own.
    accounts: bool = False


@router.post("/reset", status_code=204)
async def reset(request: Request, body: Reset | None = None) -> Response:
    limiter: RateLimiter = request.app.state.limiter
    await limiter.reset()
    clock.reset()
    request.app.state.breached = set()
    request.app.state.rehearsals.forget()
    async with request.app.state.database.sessions() as session:
        # Mail still waiting in the queue is forgotten with the mailbox, or
        # it would land in the mailbox this reset empties.
        await session.execute(
            delete(Job).where(Job.name == SEND_MAIL.name, Job.state.in_(("queued", "running")))
        )
        if body is not None and body.accounts:
            await session.execute(delete(User))
        await session.commit()
    _captured(request).clear()
    _fake_anthropic(request).forget()
    _fake_buffer(request).forget()
    _fake_youtube(request).forget()
    _fake_outside(request).forget()
    _fake_stripe(request).forget()
    _fake_oauth(request).forget()
    from harness import probe_delivery, probe_payments

    probe_payments.HEARD.clear()
    probe_delivery.forget()
    probe.DELETED.clear()
    probe.HEARD_MAIL.clear()
    return Response(status_code=204)


@router.get("/delete-hooks")
async def delete_hooks() -> dict[str, list[str]]:
    """The accounts the probe module's `delete_user_data` erased, by id, since
    the last reset: an erasure rolled back with its account isn't listed
    (K2 step 11, decision 0096)."""
    return {"deleted": list(probe.DELETED)}


@router.get("/watched")
async def watched(to: str) -> dict[str, list[dict[str, Any]]]:
    """What the probe module's `WATCH` heard of the emails to `to`, in order,
    since the last reset (hook 14, decision 0128)."""
    return {"heard": [each for each in probe.HEARD_MAIL if each["to"] == to]}


def _fake_oauth(request: Request) -> FakeOAuth:
    fake: FakeOAuth = request.app.state.fake_oauth
    return fake


class OAuthGrant(BaseModel):
    provider: Literal["test"]
    subject: str = Field(min_length=1, max_length=255)
    email: str | None = Field(default=None, max_length=320)
    email_verified: bool
    name: str | None = Field(default=None, max_length=200)


@router.post("/oauth/grant")
async def oauth_grant(body: OAuthGrant, request: Request) -> dict[str, str]:
    """A code the fake provider accepts once, for this person: the contract
    suite's way to sign in at the provider without its page."""
    code = _fake_oauth(request).grant(body.subject, body.email, body.email_verified, body.name)
    return {"code": code}


@router.get("/oauth/authorize", response_class=HTMLResponse)
async def oauth_page(request: Request) -> HTMLResponse:
    """The fake provider's own page, where a browser signs in."""
    return HTMLResponse(_fake_oauth(request).page(str(request.url)))


@router.post("/oauth/authorize")
async def oauth_approve(
    request: Request,
    challenge: str = Form(max_length=200),
    subject: str = Form(min_length=1, max_length=255),
    email: str = Form(default="", max_length=320),
    email_verified: str = Form(default=""),
    name: str = Form(default="", max_length=200),
) -> Response:
    back = _fake_oauth(request).approve(
        challenge, subject, email or None, email_verified == "1", name or None
    )
    if back is None:
        raise Problem("kernel.not_found", 404, "The test provider saw no such request.")
    return RedirectResponse(back, status_code=302)


class _SeesAuthorize:
    """Shows the fake provider each start's redirect to it, as the browser's
    visit to its page would: the contract suite starts and calls back without
    that visit (`harness.oauth_fake`)."""

    def __init__(self, app: Any, fake: FakeOAuth) -> None:
        self.app = app
        self.fake = fake

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http" or scope["path"] != "/api/auth/oauth/test/start":
            await self.app(scope, receive, send)
            return

        async def watching(message: Any) -> None:
            if message["type"] == "http.response.start":
                for name, value in message.get("headers", []):
                    if name.lower() == b"location":
                        self.fake.saw_authorize(value.decode("latin-1"))
            await send(message)

        await self.app(scope, receive, watching)


def _fake_anthropic(request: Request) -> FakeAnthropic:
    fake: FakeAnthropic = request.app.state.fake_anthropic
    return fake


def _fake_buffer(request: Request) -> FakeBuffer:
    fake: FakeBuffer = request.app.state.fake_buffer
    return fake


class BufferTrouble(BaseModel):
    """The fake Buffer's next posts go wrong in these ways, in order, and these
    addresses of the site don't answer (`harness.fake_buffer`)."""

    trouble: list[str] = Field(default_factory=list, max_length=20)
    down: list[str] = Field(default_factory=list, max_length=20)
    #: Posts Buffer has sent since, and posts deleted there, by Buffer's id.
    sent: list[str] = Field(default_factory=list, max_length=20)
    deleted: list[str] = Field(default_factory=list, max_length=20)


@router.post("/buffer", status_code=204)
async def buffer_trouble(body: BufferTrouble, request: Request) -> Response:
    fake = _fake_buffer(request)
    unknown = sorted(set(body.trouble) - {"refuse", "lose", "limit", "fault"})
    if unknown:
        raise Problem(
            "kernel.invalid_request", 422, f"The fake Buffer has no {', '.join(unknown)}."
        )
    fake.trouble.extend(body.trouble)
    fake.down.update(body.down)
    for post_id in body.sent:
        fake.posts[post_id].update(
            status="sent",
            sentAt="2026-11-24T13:00:00Z",
            externalLink=f"https://network.test/{post_id}",
        )
    for post_id in body.deleted:
        fake.posts.pop(post_id, None)
    return Response(status_code=204)


@router.get("/buffer")
async def buffer_made(request: Request) -> dict[str, Any]:
    """The posts the fake Buffer made since the last reset, oldest first."""
    return {"posts": _fake_buffer(request).made()}


def _fake_stripe(request: Request) -> FakeStripe:
    fake: FakeStripe = request.app.state.fake_stripe
    return fake


async def _deliver(request: Request, payload: bytes, signature: str, event: Any) -> dict[str, Any]:
    """A notice posted to the site's own webhook, as Stripe posts one:
    `{status, answer, event}`, the site's status and body, and what was sent."""
    transport = httpx.ASGITransport(app=request.app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url=str(request.base_url)) as client:
        answered = await client.post(
            "/api/payments/webhooks/stripe",
            content=payload,
            headers={"Stripe-Signature": signature, "Content-Type": "application/json"},
        )
    return {"status": answered.status_code, "answer": answered.json(), "event": event}


async def _send(
    request: Request, event: dict[str, Any], *, secret: str | None = None, age: int = 0
) -> dict[str, Any]:
    payload, signature = _fake_stripe(request).signed(event, secret=secret, age=age)
    return await _deliver(request, payload, signature, event)


class StripeEndpoint(BaseModel):
    """A webhook endpoint the fake Stripe lists, as the owner adds one in Stripe's dashboard."""

    url: str = Field(min_length=1, max_length=2000)
    events: list[str] = Field(default_factory=list, max_length=50)
    status: Literal["enabled", "disabled"] = "enabled"
    live: bool = False


class StripeSide(BaseModel):
    """What the fake Stripe holds next (`harness.stripe_fake`): its next calls'
    trouble, a webhook endpoint it lists, and the signing secret it signs with.
    The whole body is checked before any of it is kept."""

    trouble: list[Literal["down", "refuse", "pending_refund", "failed_refund"]] = Field(
        default_factory=list, max_length=20
    )
    endpoint: StripeEndpoint | None = None
    secret: str | None = None


@router.post("/stripe", status_code=204)
async def stripe_side(body: StripeSide, request: Request) -> Response:
    fake = _fake_stripe(request)
    fake.trouble.extend(body.trouble)
    if body.endpoint is not None:
        fake.endpoint(
            body.endpoint.url,
            body.endpoint.events,
            status=body.endpoint.status,
            live=body.endpoint.live,
        )
    if body.secret is not None:
        fake.webhook_secret = body.secret
    return Response(status_code=204)


@router.get("/stripe")
async def stripe_made(request: Request) -> dict[str, Any]:
    """The sessions the fake Stripe made since the last reset, with their lines, its refunds and its disputes."""
    fake = _fake_stripe(request)
    return {
        "sessions": fake.made(),
        "refunds": list(fake.refunds.values()),
        "disputes": list(fake.disputes.values()),
        # What the site asked Stripe to do with one, whole: what it must never ask is there too.
        "answers": [each.sent for each in fake.asked if each.path.startswith("/v1/disputes/")],
    }


class Payment(BaseModel):
    email: str = "buyer@example.test"
    name: str = "Ada Buyer"
    country: str = "US"
    rate: int = Field(default=0, ge=0, le=4)
    #: Stripe's notice held back, for a test that sends it late (`/stripe/send`).
    quiet: bool = False


@router.post("/stripe/sessions/{session_id}/pay")
async def stripe_pay(
    session_id: str, request: Request, body: Payment | None = None
) -> dict[str, Any]:
    """The buyer pays on Stripe's page; Stripe's notice is posted to the site,
    unless `quiet` holds it back: then `{status: null, answer: null, event}`."""
    given = body or Payment()
    event = _fake_stripe(request).pay(
        session_id, email=given.email, name=given.name, country=given.country, rate=given.rate
    )
    if given.quiet:
        return {"status": None, "answer": None, "event": event}
    return await _send(request, event)


@router.post("/stripe/sessions/{session_id}/expire")
async def stripe_expire(session_id: str, request: Request) -> dict[str, Any]:
    """The session lapses unpaid; Stripe's notice is posted to the site."""
    return await _send(request, _fake_stripe(request).expire(session_id))


class DashboardRefund(BaseModel):
    #: How much, in the currency's smallest unit; all that's left when not given.
    amount: int | None = Field(default=None, gt=0)


@router.post("/stripe/sessions/{session_id}/refund")
async def stripe_refund(
    session_id: str, request: Request, body: DashboardRefund | None = None
) -> dict[str, Any]:
    """Someone refunds the payment in Stripe's dashboard, all of it or `amount`;
    Stripe's notice is posted to the site."""
    amount = body.amount if body is not None else None
    return await _send(request, _fake_stripe(request).refund_in_dashboard(session_id, amount))


@router.post("/stripe/sessions/{session_id}/refunded")
async def stripe_refunded(session_id: str, request: Request) -> dict[str, Any]:
    """Stripe's notice that the charge was refunded, as the charge stands: the
    one that follows a refund the site asked for."""
    fake = _fake_stripe(request)
    return await _send(request, fake.event("charge.refunded", fake.charge_of(session_id)))


@router.post("/stripe/refunds/{refund_id}/{status}")
async def stripe_refund_settled(refund_id: str, status: str, request: Request) -> dict[str, Any]:
    """A refund reaches its end at Stripe (`succeeded` or `failed`); Stripe's
    `refund.updated` or `refund.failed` is posted to the site."""
    if status not in ("succeeded", "failed"):
        raise Problem("kernel.invalid_request", 422, "A refund ends succeeded or failed.")
    fake = _fake_stripe(request)
    if refund_id not in fake.refunds:
        raise Problem("kernel.not_found", 404, "The fake Stripe made no such refund.")
    return await _send(request, fake.settle_refund(refund_id, status))


class BankAsks(BaseModel):
    reason: str = "fraudulent"
    #: How much the bank takes; all of it when not given.
    amount: int | None = Field(default=None, gt=0)
    #: Stripe's status it opens with: a `warning_` one is only an inquiry.
    status: str = "needs_response"
    #: Stripe's notice held back, for a test that sends it late (`/stripe/send`).
    quiet: bool = False


@router.post("/stripe/sessions/{session_id}/dispute")
async def stripe_dispute(
    session_id: str, request: Request, body: BankAsks | None = None
) -> dict[str, Any]:
    """The buyer's bank takes the payment back; Stripe's notice is posted to the
    site, unless `quiet` holds it back."""
    given = body or BankAsks()
    event = _fake_stripe(request).dispute(
        session_id, reason=given.reason, amount=given.amount, status=given.status
    )
    if given.quiet:
        return {"status": None, "answer": None, "event": event}
    return await _send(request, event)


@router.post("/stripe/disputes/{dispute_id}/{status}")
async def stripe_dispute_moves(
    dispute_id: str, status: str, request: Request, quiet: bool = False
) -> dict[str, Any]:
    """A dispute goes on at Stripe (`under_review`, `won`, `lost`, `warning_closed`);
    Stripe's notice is posted to the site, unless `quiet` holds it back."""
    fake = _fake_stripe(request)
    if dispute_id not in fake.disputes:
        raise Problem("kernel.not_found", 404, "The fake Stripe made no such dispute.")
    event = fake.move_dispute(dispute_id, status)
    if quiet:
        return {"status": None, "answer": None, "event": event}
    return await _send(request, event)


class Notice(BaseModel):
    """An event posted to the site as Stripe would, signed with `secret` (the
    fake's own by default) `age` seconds ago, or with `signature` as given."""

    event: dict[str, Any]
    secret: str | None = None
    age: int = 0
    signature: str | None = None


@router.post("/stripe/send")
async def stripe_send(body: Notice, request: Request) -> dict[str, Any]:
    if body.signature is not None:
        return await _deliver(request, json.dumps(body.event).encode(), body.signature, body.event)
    return await _send(request, body.event, secret=body.secret, age=body.age)


@router.get("/stripe/checkout/{session_id}", response_class=HTMLResponse)
async def stripe_page(session_id: str, request: Request) -> HTMLResponse:
    """Stripe's hosted page, for the end-to-end tests: the lines, the total and Pay."""
    return HTMLResponse(_fake_stripe(request).page(session_id))


@router.post("/stripe/checkout/{session_id}/pay")
async def stripe_page_pay(
    session_id: str,
    request: Request,
    email: str = Form(...),
    name: str = Form(...),
    rate: int = Form(0),
) -> Response:
    """Pay on the hosted page: Stripe's notice posted to the site, then back to
    the seller's page. A session that isn't Stripe's is 404; one closed or past
    its deadline (a page left open) is 409 with the page saying so, paying nothing."""
    fake = _fake_stripe(request)
    if session_id not in fake.sessions:
        return HTMLResponse(fake.page(session_id), status_code=404)
    try:
        paid = fake.pay(session_id, email=email, name=name, rate=rate)
    except ValueError:
        return HTMLResponse(fake.page(session_id), status_code=409)
    await _send(request, paid)
    return RedirectResponse(str(fake.sessions[session_id]["success_url"]), status_code=303)


def _fake_youtube(request: Request) -> FakeYouTube:
    fake: FakeYouTube = request.app.state.fake_youtube
    return fake


class YouTubeVideos(BaseModel):
    """The fake YouTube's titles by video id, and the ids that answer 404 or
    too late (`harness.fake_youtube`)."""

    titles: dict[str, str] = Field(default_factory=dict, max_length=20)
    down: list[str] = Field(default_factory=list, max_length=20)
    slow: list[str] = Field(default_factory=list, max_length=20)


@router.post("/youtube", status_code=204)
async def youtube_videos(body: YouTubeVideos, request: Request) -> Response:
    fake = _fake_youtube(request)
    fake.titles.update(body.titles)
    fake.down.update(body.down)
    fake.slow.update(body.slow)
    return Response(status_code=204)


@router.get("/youtube")
async def youtube_asked(request: Request) -> dict[str, Any]:
    """Every address the fake YouTube was asked since the last reset, oldest first."""
    return {"asked": list(_fake_youtube(request).asked)}


def _fake_outside(request: Request) -> FakeOutside:
    fake: FakeOutside = request.app.state.fake_outside
    return fake


class OutsideAnswers(BaseModel):
    """What other sites' addresses answer from now on (`harness.fake_outside`): every
    one that isn't here answers 200."""

    answers: dict[str, Says] = Field(max_length=100)


@router.post("/outside", status_code=204)
async def outside_answers(body: OutsideAnswers, request: Request) -> Response:
    _fake_outside(request).answers.update(body.answers)
    return Response(status_code=204)


@router.get("/outside")
async def outside_asked(request: Request) -> dict[str, list[str]]:
    """Every request another site was sent since the last reset, oldest first."""
    return {"asked": list(_fake_outside(request).asked)}


class AiAnswer(BaseModel):
    """One answer of the fake Anthropic's: `words` as a message's text, or
    `answer` as its JSON text, or an error `status`."""

    words: str | None = None
    answer: dict[str, Any] | None = None
    status: int = Field(default=200, ge=200, le=599)
    stop_reason: str = "end_turn"


class AiAnswers(BaseModel):
    answers: list[AiAnswer] = Field(min_length=1, max_length=50)


@router.post("/ai", status_code=204)
async def ai_answers(body: AiAnswers, request: Request) -> Response:
    """The fake Anthropic answers these next, in order (decision 0058)."""
    for given in body.answers:
        _fake_anthropic(request).queue(
            given.words, answer=given.answer, status=given.status, stop_reason=given.stop_reason
        )
    return Response(status_code=204)


@router.get("/ai")
async def ai_asked(request: Request) -> dict[str, Any]:
    """Every request the fake Anthropic was sent since the last reset, oldest first."""
    return {
        "asked": [
            {"method": a.method, "path": a.path, "key": a.key, "beta": a.beta, "body": a.body}
            for a in _fake_anthropic(request).asked
        ]
    }


@router.post("/breached", status_code=204)
async def breached(body: Breached, request: Request) -> Response:
    """The fake breach lookup reports these passwords as breached until the
    next reset; it knows of no others, so the suite never goes online."""
    request.app.state.breached = set(request.app.state.breached) | set(body.passwords)
    return Response(status_code=204)


def _captured(request: Request) -> CapturingMailer:
    captured: CapturingMailer = request.app.state.captured_mail
    return captured


@router.post("/jobs/run", status_code=204)
async def run_jobs(request: Request) -> Response:
    """Runs every job that is due, and waits for any another worker holds,
    so the suite reads a settled queue (kernel.worker.Worker.run_due)."""
    await request.app.state.worker.run_due()
    return Response(status_code=204)


@router.get("/files")
async def stored_file(key: str) -> Response:
    """The private file stored at `key`, as stored: the suite reads what a
    signed link would download, since it can't reach the store itself."""
    found = await storage.get(key)
    if found is None:
        raise Problem("harness.no_file", 404, "No file is stored there.")
    return Response(found.data, media_type=found.content_type)


@router.get("/mail")
async def mail(to: str, request: Request, full: bool = False) -> dict[str, list[dict[str, Any]]]:
    """What the app's mailer was handed for `to`, oldest first, once every
    due job has run: a mail is a `kernel.send_mail` job, so "nothing more
    was sent" means nothing more is waiting to be sent either. With `full`,
    each message's HTML and headers too (a newsletter's RFC 8058 pair)."""
    await request.app.state.worker.run_due()
    found: list[dict[str, Any]] = []
    for message in _captured(request).to(to):
        shown: dict[str, Any] = {"to": message.to, "subject": message.subject, "text": message.text}
        if full:
            shown |= {"html": message.html, "headers": dict(message.headers or {})}
        found.append(shown)
    return {"messages": found}


class NewUser(BaseModel):
    email: str = Field(max_length=320)
    password: str | None = None
    roles: list[str] = Field(default_factory=lambda: ["member"])
    verified: bool = False
    totp: bool = False


@router.post("/users", status_code=201)
async def users(body: NewUser, request: Request) -> dict[str, str]:
    """An account, made without judging its password (the suite needs ones a
    person couldn't choose): its roles (member by default), a verified
    address, and a confirmed TOTP whose secret comes back."""
    passwords = request.app.state.passwords
    async with request.app.state.database.sessions() as db:
        unknown = sorted(set(body.roles) - set(await db.scalars(select(Role.id))))
        if unknown:
            raise Problem("harness.unknown_role", 422, f"There's no role {', '.join(unknown)}.")
        user = User(
            email=body.email,
            email_normal=normal_email(body.email),
            password_hash=await passwords.hash(body.password) if body.password else None,
            email_verified_at=clock.now() if body.verified else None,
        )
        db.add(user)
        await db.flush()
        for role in body.roles:
            db.add(UserRole(user_id=user.id, role_id=role))
        made = {"id": str(user.id)}
        if body.totp:
            secret = pyotp.random_base32()
            db.add(
                Totp(user_id=user.id, secret_sealed=crypto.seal(secret), confirmed_at=clock.now())
            )
            made["totp_secret"] = secret
        await db.commit()
    return made


class NewJob(BaseModel):
    name: str = Field(max_length=jobs.MAX_NAME)
    sealed: bool = False
    key: str | None = None


@router.post("/jobs", status_code=201)
async def new_job(body: NewJob, request: Request) -> dict[str, str]:
    """A job queued now, with an empty payload: the probe modules' (`probe.fail`
    fails on its one try), or any well-formed name, which nothing runs."""
    async with request.app.state.database.sessions() as db:
        try:
            made = await jobs.enqueue(db, body.name, {}, key=body.key, sealed=body.sealed)
        except ValueError as error:
            raise Problem("harness.bad_job", 422, str(error)) from None
        if made is None:
            raise Problem("harness.job_waiting", 409, "A job of that name and key is waiting.")
        await db.commit()
    return {"id": str(made)}


class Restored(BaseModel):
    #: When the copy was made; an hour ago unless told.
    copied_at: datetime | None = None
    #: The accounts deleted since the copy, by id.
    erased: list[uuid.UUID] = Field(default_factory=list)


@router.post("/restored")
async def restored(body: Restored, request: Request) -> dict[str, Any]:
    """What a restore runs on the database it put back, before the site starts
    on it (hook 13): 200 with what was done, in counts, the modules whose part
    ran, and what's left for a person, in sentences."""
    copied_at = body.copied_at or clock.now() - timedelta(hours=1)
    async with request.app.state.database.sessions() as db:
        settled = await recovery.settle(db, copied_at, erased=body.erased)
        await db.commit()
    return asdict(settled)


class SeedNow(BaseModel):
    #: Stands for MECHFRAME_ALLOW_SEED=1 in the environment of the command a
    #: site runs (`python -m app.seed`), which a suite can't set on a server
    #: that's running: without it, seeding refuses, as the command does.
    allow: bool = False


@router.post("/seed")
async def seed_now(request: Request, body: SeedNow | None = None) -> dict[str, list[str]]:
    """Every installed module's seed data, the probe's among them, through
    `kernel.seed.run` (hook 4): 200 `{"seeded": [ids]}`, in the order run;
    403 `harness.seed_refused` without `allow`."""
    environ = {seed.ALLOW: "1"} if body is not None and body.allow else {}
    installed = list(request.app.state.modules.installed.values())
    async with request.app.state.database.sessions() as db:
        try:
            seeded = await seed.run(db, installed, environ=environ)
        except seed.Refused as refusal:
            raise Problem("harness.seed_refused", 403, str(refusal)) from None
    return {"seeded": seeded}


@router.post("/clock", status_code=204)
async def move_clock(body: Advance) -> Response:
    clock.advance(body.advance)
    return Response(status_code=204)


@router.get("/routes")
async def routes(request: Request) -> dict[str, Any]:
    """The route audit's list, then every admin route (a path segment `admin`)
    and every step-up route, each method as `METHOD /path/{template}`."""
    app: FastAPI = request.app
    admin: set[str] = set()
    step_up: set[str] = set()
    for context in iter_route_contexts(app.routes):
        path = context.path or ""
        if not isinstance(context.original_route, APIRoute) or not path.startswith("/api/"):
            continue
        entries = {f"{method} {path}" for method in context.methods or ()}
        if "admin" in path.split("/"):
            admin |= entries
        if needs_step_up(context.dependant):
            step_up |= entries
    return {"undeclared": undeclared(app), "admin": sorted(admin), "step_up": sorted(step_up)}


def enabled() -> bool:
    return os.environ.get("HARNESS_TEST_SUPPORT") == "1"


def build_test_app(
    database_url: str | None = None,
    *,
    env_file: bool = True,
    options: Mapping[str, object] | None = None,
) -> FastAPI:
    """The harness's app with the test-support routes at /api/_test, on
    `database_url` when given (else DATABASE_URL). With `env_file=False` it
    reads no .env, only the environment: the end-to-end server's way, so a
    local .env's settings never reach it (cubic on #79). It gives no module
    options unless given `options` (hook 12): each suite says what it needs,
    and `harness.options.OPTIONS` are the harness's own app's."""
    if not enabled():
        raise RuntimeError("HARNESS_TEST_SUPPORT=1 is needed to mount the test-support routes.")
    given: dict[str, Any] = {"sign_up_mode": "open"}
    if database_url:
        given["database_url"] = database_url
    if not env_file:
        given["_env_file"] = None
    config = KernelConfig(**given)
    captured = CapturingMailer()

    async def fake_range(prefix: str) -> str:
        """The range API's answer, from the passwords given to /breached."""
        lines = []
        for password in app.state.breached:
            digest = hashlib.sha1(normal(password).encode(), usedforsecurity=False)
            hexed = digest.hexdigest().upper()
            if hexed.startswith(prefix):
                lines.append(f"{hexed[5:]}:1")
        return "\n".join(lines)

    from harness import probe_delivery, probe_orders, probe_payments

    app = create_app(
        modules=[
            *discover(),
            *probe.MODULES,
            *probe_payments.MODULES,
            *probe_delivery.MODULES,
            *probe_orders.MODULES,
        ],
        config=config,
        mailer=captured,
        breach_lookup=fake_range,
        options=options,
    )
    app.state.captured_mail = captured
    app.state.breached = set()
    # Every AI call goes to the fake, never to Anthropic (decision 0058).
    fake = FakeAnthropic()
    ai.use_transport(fake.transport)
    app.state.fake_anthropic = fake
    # And every Buffer call to its fake, never to Buffer (decision 0067).
    from social import buffer as social_buffer  # on the path once the modules are loaded

    fake_buffer = FakeBuffer()
    social_buffer.use_transport(fake_buffer.transport)
    app.state.fake_buffer = fake_buffer
    # And every YouTube title to its fake, never to YouTube (decision 0073).
    from featured import youtube as featured_youtube

    fake_youtube = FakeYouTube()
    featured_youtube.use_transport(fake_youtube.transport)
    app.state.fake_youtube = fake_youtube
    # And every address a person typed to its fake, never to another site (decision
    # 0150), with no wait between two: none of them is anyone's.
    from link_check import asking

    fake_outside = FakeOutside()
    outside.use(fake_outside.transport)
    asking.GAP_SECONDS = 0.0
    app.state.fake_outside = fake_outside
    # And every Stripe call to its fake, never to Stripe (decision 0086).
    from payments import stripe_api as payments_stripe

    fake_stripe = FakeStripe(pay_page=f"{config.site_url.rstrip('/')}/api/_test/stripe/checkout")
    payments_stripe.use_transport(fake_stripe.transport)
    app.state.fake_stripe = fake_stripe
    # And every outside sign-in to the fake `test` provider, never to Google (decision 0095).
    fake_oauth = FakeOAuth(site_url=config.site_url)
    oauth.install_provider(fake_oauth.provider, fake_oauth.keys)
    oauth.use_transport(fake_oauth.transport)
    app.state.fake_oauth = fake_oauth
    app.add_middleware(_SeesAuthorize, fake=fake_oauth)
    app.include_router(router, prefix="/api/_test")
    started = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(running: FastAPI) -> AsyncIterator[None]:
        """The kernel's start, then the probe's tables (`probe.TABLES`), which
        no migration makes."""
        async with started(running):
            async with running.state.database.engine.begin() as connection:
                await connection.run_sync(probe.TABLES.create_all)
            yield

    app.router.lifespan_context = lifespan
    return app
