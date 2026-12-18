"""Signing in with an outside provider, at /api/auth (SPEC.md 14.2 to 14.4;
decision 0095; `dev plans/contracts/k2-oauth.md` §2), and the owner's page for
its keys at /api/kernel/admin/oauth. The providers, the state and the
exchange are in `oauth.py`.

**Start** (`GET /oauth/{provider}/start?next=&link=`) keeps a state bound to
this browser's `__Host-mf_oauth` cookie and sends the browser to the
provider. `link=1` links a provider to the signed-in account, which needs a
sign-in within 10 minutes (14.4) and a verified address (14.3), and is
refused when another site set the navigation off (`Sec-Fetch-Site`), as a
write from another site is.

**The callback** checks the state first: missing, unknown, used, expired,
another provider's or another browser's is 400 `auth.oauth_state_invalid`,
and nothing else happens. Then the code is exchanged, the ID token checked,
and the browser sent on (302):

- a known identity (provider and subject) signs its account in, through the
  second-factor step when it has one, as a password does;
- an unknown one whose address the provider verified, matching an account
  whose address is verified, is linked, audited and mailed, and signs in;
- an unknown one matching an account where either address isn't verified
  links nothing: `/sign-in?link=<provider>`, to sign in the usual way and
  link from the account page (14.3);
- an unknown one matching no account signs up while the site's mode is
  open and the provider says the address is verified, the account's address
  verified with it; invite-only and closed go to `/sign-in?oauth=closed`. An
  address the provider hasn't verified makes no account
  (`/sign-in?oauth=unverified`): the identity would be a way in added before
  the address is proven, which 14.3 forbids, and whoever later proves it, by
  a reset or the verification link, would inherit an account a stranger's
  provider still signs in to;
- a link attaches the identity to the account that started it, still
  signed in here; when another account has it, back to `next` with
  `oauth=taken` (the owner, 2026-12-08), audited.

The second-factor step is `/sign-in?oauth=second_factor`, with the
challenge, the methods and `next` in the fragment, which no server or
`Referer` sees; the page sends them on to `POST /sign-in/second-factor` as
the password's answer would. Anything else that stops a sign-in after the
state (the person cancelled at the provider, the provider refused the code,
the ID token didn't hold up, the account can't sign in) is audited with its
reason and goes to `/sign-in?oauth=failed`, or to `next` with `oauth=failed`
for a link. `next` is kept only when it's a path on this site.

**A browser refused at either address gets a page, not JSON** (KS2, decision
0111): a request whose `Accept` has `text/html` is sent (302) to
`/sign-in?oauth=failed`, or for a link to `/account?oauth=failed`, or to sign
in first. The addresses are fixed, with nothing of the request in them.
Anything else still gets the problem and its status.

**Unlinking** needs a recent sign-in and leaves a way in: a password, a
passkey or another identity (409 `auth.last_sign_in_method`). Both linking
and unlinking are audited and mailed (14.3).

**The keys** are the owner's alone (`kernel.oauth.manage`, granted to no
role, as payments' key is, decision 0086), saved after a recent sign-in and
sealed; the Settings form can't change them (`oauth.OWN_ROUTE`).
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Coroutine
from typing import Annotated, Any, Literal
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import RedirectResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import delete, exists, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import Response

from kernel import clock, events
from kernel.access import public
from kernel.answers import Answer, Id, When
from kernel.auth import accounts, audit, mails, oauth, second_factor, sessions, sign_up
from kernel.auth.dependencies import (
    current_user,
    require_permission,
    require_recent_auth,
    signed_in,
)
from kernel.auth.models import Identity, Passkey, User, UserRole
from kernel.auth.names import clean_name
from kernel.auth.routes import open_session
from kernel.auth.sessions import Resumed
from kernel.config import KernelConfig
from kernel.db import get_db
from kernel.email import queue_message
from kernel.errors import Problem
from kernel.ratelimit import rate_limit
from kernel.settings import settings


class _Page(APIRoute):
    """A route a browser opens as a page: its refusals, the limit's too, send
    a browser on to a page that can say so (KS2)."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        answer = super().get_route_handler()

        async def handler(request: Request) -> Response:
            try:
                return await answer(request)
            except (Problem, RequestValidationError) as refused:
                if "text/html" not in request.headers.get("accept", ""):
                    raise
                status = refused.status if isinstance(refused, Problem) else 422
                return _redirect(_refused_to(request, status))

        return handler


def _refused_to(request: Request, status: int) -> str:
    """The page for a refusal: the account's own for a link, which only someone
    signed in starts. Fixed addresses: nothing of the request goes into them."""
    if request.query_params.get("link") != "1":
        return "/sign-in?oauth=failed"
    return "/sign-in?next=%2Faccount" if status == 401 else "/account?oauth=failed"


router = APIRouter()
#: Start and the callback, the two addresses a browser opens.
pages = APIRouter(route_class=_Page)
admin_router = APIRouter(tags=["kernel"])

#: Starts and callbacks per browser address, as sign-in's own limit (14.6).
LIMIT = "10/1m"
MANAGE = "kernel.oauth.manage"
_PROVIDER = Annotated[str, Path(alias="provider", max_length=32)]
_REDIRECT: dict[int | str, dict[str, Any]] = {
    302: {"description": "To the provider, or on to the page the sign-in was for."}
}


def _config(request: Request) -> KernelConfig:
    config: KernelConfig = request.app.state.config
    return config


def _unknown_provider() -> Problem:
    return Problem(
        "auth.oauth_provider_unknown", 404, "This site doesn't sign in with that provider."
    )


def _redirect(to: str) -> RedirectResponse:
    return RedirectResponse(to, status_code=302)


def _with(path: str, **query: str) -> str:
    """`path` with `query` added to any it already has, before any fragment."""
    path, hash_, fragment = path.partition("#")
    joined = f"{path}{'&' if '?' in path else '?'}{urlencode(query)}"
    return f"{joined}{hash_}{fragment}"


# --- what these routes answer -------------------------------------------------------------


class ProviderView(Answer):
    id: str
    name: str


class Providers(Answer):
    providers: list[ProviderView]


class IdentityView(Answer):
    id: Id
    provider: str
    email: str | None
    created_at: When
    last_used_at: When | None


class Identities(Answer):
    items: list[IdentityView]


# --- the sign-in page's buttons ----------------------------------------------------------


@router.get("/oauth/providers", dependencies=[Depends(public)], response_model=Providers)
async def providers(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """The providers switched on, for the sign-in page."""
    found = await oauth.providers_on(db)
    return {"providers": [{"id": each.id, "name": each.name} for each in found]}


# --- start ---------------------------------------------------------------------------------


@pages.get(
    "/oauth/{provider}/start",
    dependencies=[Depends(public), Depends(rate_limit(LIMIT))],
    response_class=RedirectResponse,
    status_code=302,
    responses=_REDIRECT,
)
async def start(
    provider_id: _PROVIDER,
    request: Request,
    db: AsyncSession = Depends(get_db),
    next_path: str | None = Query(default=None, alias="next"),
    link: bool = False,
) -> Response:
    on = await oauth.keys_of(db, provider_id)
    if on is None:
        raise _unknown_provider()
    provider, keys = on
    link_user: uuid.UUID | None = None
    if link:
        if request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
            raise Problem(
                "kernel.cross_site_write", 403, "This request didn't come from this site."
            )
        resumed = await signed_in(request, db)
        if not sessions.recent(resumed.session):
            raise Problem("auth.step_up_required", 403, "Confirm it's you to continue.")
        if resumed.user.email_verified_at is None:
            raise Problem(
                "auth.email_unverified",
                403,
                "Verify your email address before linking another way to sign in.",
            )
        link_user = resumed.user.id
    held = request.cookies.get(oauth.COOKIE)
    # A browser keeps one cookie, so two tabs started together both come back.
    cookie = held if oauth.plausible(held) and held is not None else oauth.new_token()
    redirect = oauth.redirect_uri(_config(request), provider)
    state, verifier, nonce = await oauth.keep_state(
        db, provider, cookie=cookie, next_path=oauth.safe_next(next_path), link_user_id=link_user
    )
    await db.commit()
    response = _redirect(
        oauth.authorize_url(provider, keys, redirect, state=state, verifier=verifier, nonce=nonce)
    )
    response.set_cookie(
        oauth.COOKIE,
        cookie,
        max_age=int(oauth.LIFETIME.total_seconds()),
        path="/",
        secure=True,
        httponly=True,
        samesite="lax",
    )
    return response


# --- the callback --------------------------------------------------------------------------


@pages.get(
    "/oauth/{provider}/callback",
    dependencies=[Depends(public), Depends(rate_limit(LIMIT))],
    response_class=RedirectResponse,
    status_code=302,
    responses=_REDIRECT,
)
async def callback(
    provider_id: _PROVIDER,
    request: Request,
    db: AsyncSession = Depends(get_db),
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> Response:
    taken = await oauth.take_state(db, provider_id, state, request.cookies.get(oauth.COOKIE))
    if taken is None:
        await db.rollback()
        raise Problem(
            "auth.oauth_state_invalid",
            400,
            "This sign-in has expired or was started in another browser. Start again.",
        )
    await db.commit()  # the state is used, whatever happens next
    on = await oauth.keys_of(db, provider_id)
    if error is not None or not code or len(code) > 2048 or on is None:
        reason = "cancelled" if error is not None else "no_code" if on is not None else "off"
        return await _failed(request, db, provider_id, reason, taken)
    provider, keys = on
    try:
        claims = await oauth.exchange(
            provider,
            keys,
            oauth.redirect_uri(_config(request), provider),
            code=code,
            verifier=taken.verifier,
            nonce=taken.nonce,
        )
    except oauth.Refused as refused:
        return await _failed(request, db, provider_id, refused.reason, taken)
    if taken.link_user_id is not None:
        return await _link(request, db, provider, claims, taken)
    return await _sign_in(request, db, provider, claims, taken)


async def _failed(
    request: Request,
    db: AsyncSession,
    provider_id: str,
    reason: str,
    taken: oauth.State,
    *,
    subject: uuid.UUID | None = None,
) -> Response:
    await db.rollback()
    who = subject or taken.link_user_id
    audit.record(
        db,
        request,
        "auth.sign_in",
        "failure",
        subject=who,
        details={"method": f"oauth:{provider_id}", "reason": reason},
    )
    await db.commit()
    if taken.link_user_id is not None:
        return _redirect(_with(taken.next, oauth="failed"))
    return _redirect("/sign-in?oauth=failed")


async def _identity(db: AsyncSession, provider_id: str, subject: str) -> Identity | None:
    found: Identity | None = await db.scalar(
        select(Identity)
        .where(Identity.provider == provider_id, Identity.subject == subject)
        .execution_options(populate_existing=True)
    )
    return found


def _keep_name(user: User, claims: oauth.Claims) -> None:
    """The provider's name for the person, kept when the account has none:
    Apple sends it only once (14.3)."""
    if user.display_name or not claims.name:
        return
    try:
        user.display_name = clean_name(claims.name)
    except ValueError:
        return


async def _add_identity(
    db: AsyncSession, user_id: uuid.UUID, provider: oauth.Provider, claims: oauth.Claims
) -> bool:
    """Link the identity to `user_id`; False when another request linked it first."""
    made = await db.scalar(
        insert(Identity)
        .values(
            id=uuid.uuid4(),
            user_id=user_id,
            provider=provider.id,
            subject=claims.subject,
            email=claims.email,
            email_verified=claims.email_verified,
            last_used_at=clock.now(),
        )
        .on_conflict_do_nothing(index_elements=[Identity.provider, Identity.subject])
        .returning(Identity.id)
    )
    return made is not None


async def _linked(
    request: Request, db: AsyncSession, user: User, provider: oauth.Provider, how: str
) -> None:
    audit.record(
        db,
        request,
        "auth.identity_linked",
        "success",
        actor=user.id,
        subject=user.id,
        details={"provider": provider.id, "how": how},
    )
    await queue_message(
        db,
        user.email,
        *mails.rendered(
            "kernel.identity_linked", provider=provider.name, when=mails.when(clock.now())
        ),
    )


async def _sign_in(
    request: Request,
    db: AsyncSession,
    provider: oauth.Provider,
    claims: oauth.Claims,
    taken: oauth.State,
) -> Response:
    identity = await _identity(db, provider.id, claims.subject)
    if identity is not None:
        await accounts.lock(db, identity.user_id)
        user = await db.get(User, identity.user_id, populate_existing=True)
        if user is None or user.status not in accounts.SIGNS_IN:
            return await _failed(
                request, db, provider.id, "account", taken, subject=identity.user_id
            )
        identity.email, identity.email_verified = claims.email, claims.email_verified
        identity.last_used_at = clock.now()
        return await _enter(request, db, user, provider, taken.next)
    if claims.email is None:
        return await _failed(request, db, provider.id, "no_email", taken)
    found = await accounts.by_email(db, claims.email)
    if found is not None:
        await accounts.lock(db, found.id)
        user = await db.get(User, found.id, populate_existing=True)
        if user is None or user.status not in accounts.SIGNS_IN:
            return await _failed(request, db, provider.id, "account", taken, subject=found.id)
        if user.email_normal != accounts.normal_email(claims.email):
            # Its address changed between the lookup and the lock (Codex on #235).
            return await _failed(
                request, db, provider.id, "address_changed", taken, subject=user.id
            )
        if not (claims.email_verified and user.email_verified_at is not None):
            # 14.3: nothing links on its own unless both addresses are verified.
            await _failed(request, db, provider.id, "link_needed", taken, subject=user.id)
            return _redirect(f"/sign-in?link={provider.id}")
        if not await _add_identity(db, user.id, provider, claims):
            return await _failed(request, db, provider.id, "linked_meanwhile", taken)
        _keep_name(user, claims)
        await _linked(request, db, user, provider, "verified_address")
        return await _enter(request, db, user, provider, taken.next)
    return await _sign_up(request, db, provider, claims, taken)


async def _sign_up(
    request: Request,
    db: AsyncSession,
    provider: oauth.Provider,
    claims: oauth.Claims,
    taken: oauth.State,
) -> Response:
    if await sign_up.sign_up_mode(db) != "open":
        await _failed(request, db, provider.id, "sign_up_closed", taken)
        return _redirect("/sign-in?oauth=closed")
    if not claims.email_verified:
        # No account for an address nobody has proven (14.3; see the docstring).
        await _failed(request, db, provider.id, "email_unverified", taken)
        return _redirect("/sign-in?oauth=unverified")
    email = claims.email or ""
    now = clock.now()
    made: uuid.UUID | None = await db.scalar(
        insert(User)
        .values(
            email=email,
            email_normal=accounts.normal_email(email),
            password_hash=None,
            email_verified_at=now,
        )
        .on_conflict_do_nothing(index_elements=[User.email_normal])
        .returning(User.id)
    )
    if made is None:  # an account took the address meanwhile: as a match would
        await _failed(request, db, provider.id, "link_needed", taken)
        return _redirect(f"/sign-in?link={provider.id}")
    db.add(UserRole(user_id=made, role_id=sign_up.MEMBER))
    await events.emit(db, "auth.user.created", events.UserCreated(user_id=made))
    # Verified as it's made: downloads joins a guest's purchases on this (CodeRabbit on #235).
    await events.emit(db, "auth.user.verified", events.UserVerified(user_id=made, email=email))
    if not await _add_identity(db, made, provider, claims):
        return await _failed(request, db, provider.id, "linked_meanwhile", taken)
    audit.record(
        db,
        request,
        "auth.sign_up",
        "success",
        actor=made,
        subject=made,
        details={"method": f"oauth:{provider.id}"},
    )
    user = await db.get(User, made, populate_existing=True)
    if user is None:  # pragma: no cover - made in this transaction
        raise RuntimeError("The new account is gone.")
    _keep_name(user, claims)
    return await _enter(request, db, user, provider, taken.next)


async def _enter(
    request: Request, db: AsyncSession, user: User, provider: oauth.Provider, next_path: str
) -> Response:
    """Sign the account in, or open its second-factor step. A provider is one
    factor: an account with a second factor still gives it (contract §6)."""
    method = f"oauth:{provider.id}"
    methods = await second_factor.methods_of(db, user.id)
    if methods:
        challenge = await second_factor.open_challenge(db, user, method=method)
        await db.commit()
        fragment = urlencode(
            {"challenge": challenge, "methods": ",".join(methods), "next": next_path}
        )
        return _redirect(f"/sign-in?oauth=second_factor#{fragment}")
    token, session = await open_session(request, db, user, second_factor=False, method=method)
    await db.commit()
    response = _redirect(next_path)
    sessions.set_session_cookie(response, token, session)
    sessions.set_device_cookie(response, user)
    return response


async def _link(
    request: Request,
    db: AsyncSession,
    provider: oauth.Provider,
    claims: oauth.Claims,
    taken: oauth.State,
) -> Response:
    """Attach the identity to the account that started the link, while that
    account is still signed in here."""
    try:
        resumed = await signed_in(request, db)
    except Problem:  # signed out since the start: a page, not a JSON 401
        return await _failed(request, db, provider.id, "not_the_account", taken)
    if resumed.user.id != taken.link_user_id:
        return await _failed(request, db, provider.id, "not_the_account", taken)
    user = await accounts.held(db, resumed.user.id, resumed.session.id)
    identity = await _identity(db, provider.id, claims.subject)
    if identity is not None:
        if identity.user_id != user.id:
            audit.record(
                db,
                request,
                "auth.identity_linked",
                "failure",
                actor=user.id,
                subject=user.id,
                details={"provider": provider.id, "reason": "taken"},
            )
            await db.commit()
            # A page that can say why, not JSON on a navigation (the owner, 2026-12-08).
            return _redirect(_with(taken.next, oauth="taken"))
        identity.email, identity.email_verified = claims.email, claims.email_verified
        identity.last_used_at = clock.now()
        await db.commit()
        return _redirect(taken.next)
    if not await _add_identity(db, user.id, provider, claims):
        return await _failed(request, db, provider.id, "linked_meanwhile", taken)
    _keep_name(user, claims)
    await _linked(request, db, user, provider, "account_page")
    await db.commit()
    return _redirect(taken.next)


router.include_router(pages)


# --- the account's identities -----------------------------------------------------------


def _view(identity: Identity) -> dict[str, Any]:
    return {
        "id": str(identity.id),
        "provider": identity.provider,
        "email": identity.email,
        "created_at": identity.created_at.isoformat(),
        "last_used_at": identity.last_used_at.isoformat() if identity.last_used_at else None,
    }


@router.get("/identities", response_model=Identities)
async def identities(
    user: User = Depends(current_user), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    found = await db.scalars(
        select(Identity)
        .where(Identity.user_id == user.id)
        .order_by(Identity.created_at, Identity.id)
    )
    return {"items": [_view(identity) for identity in found]}


@router.delete("/identities/{id}", status_code=204)
async def unlink(
    identity_id: Annotated[uuid.UUID, Path(alias="id")],
    request: Request,
    user: User = Depends(require_recent_auth()),
    resumed: Resumed = Depends(signed_in),
    db: AsyncSession = Depends(get_db),
) -> Response:
    user = await accounts.held(db, user.id, resumed.session.id)
    identity = await db.scalar(
        select(Identity).where(Identity.id == identity_id, Identity.user_id == user.id)
    )
    if identity is None:
        await db.rollback()
        raise Problem(
            "auth.identity_not_found", 404, "There's no such linked account on this account."
        )
    others = await db.scalar(
        select(func.count())
        .select_from(Identity)
        .where(Identity.user_id == user.id, Identity.id != identity.id)
    )
    passkey = await db.scalar(select(exists().where(Passkey.user_id == user.id)))
    if user.password_hash is None and not passkey and not others:
        await db.rollback()
        raise Problem(
            "auth.last_sign_in_method",
            409,
            "This is the only way into your account. Set a password or add a passkey first.",
        )
    name = oauth.provider_name(identity.provider)
    await db.execute(delete(Identity).where(Identity.id == identity.id))
    audit.record(
        db,
        request,
        "auth.identity_unlinked",
        "success",
        actor=user.id,
        subject=user.id,
        details={"provider": identity.provider},
    )
    await queue_message(
        db,
        user.email,
        *mails.rendered("kernel.identity_unlinked", provider=name, when=mails.when(clock.now())),
    )
    await db.commit()
    return Response(status_code=204)


# --- the owner's page for the keys -----------------------------------------------------


class ProviderKeys(Answer):
    id: str
    name: str
    #: Where the keys in use come from: saved here, the host's variables, or none (off).
    source: Literal["settings", "environment", "none"]
    #: The client id in use (never the secret): not a secret, and it tells which app.
    client_id: str
    #: A saved secret no key opens (ENCRYPTION_KEYS changed): save the pair again.
    unreadable: bool
    #: The address to register with the provider, exactly.
    redirect_uri: str


class KeysPage(Answer):
    providers: list[ProviderKeys]


class KeysBody(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    client_id: str = Field(max_length=oauth.MAX_CLIENT_ID)
    client_secret: SecretStr = Field(max_length=oauth.MAX_SECRET)


async def _page(request: Request, db: AsyncSession) -> dict[str, Any]:
    shown = []
    for provider in oauth.PROVIDERS.values():
        state = await oauth.key_state(db, provider)
        shown.append(
            {
                "id": provider.id,
                "name": provider.name,
                "source": state.source,
                "client_id": state.client_id,
                "unreadable": state.unreadable,
                "redirect_uri": oauth.redirect_uri(_config(request), provider),
            }
        )
    return {"providers": shown}


def _kernel_provider(provider_id: str) -> oauth.Provider:
    provider = oauth.PROVIDERS.get(provider_id)
    if provider is None:
        raise _unknown_provider()
    return provider


@admin_router.get(
    "/admin/oauth", dependencies=[Depends(require_permission(MANAGE))], response_model=KeysPage
)
async def keys_page(request: Request, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    return await _page(request, db)


@admin_router.put("/admin/oauth/{provider}", response_model=KeysPage)
async def save_keys(
    provider_id: _PROVIDER,
    body: KeysBody,
    request: Request,
    user: User = Depends(require_permission(MANAGE)),
    _: User = Depends(require_recent_auth()),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    provider = _kernel_provider(provider_id)
    client_id, secret = body.client_id.strip(), body.client_secret.get_secret_value().strip()
    errors = {
        name: [problem]
        for name, problem in (
            ("client_id", oauth.key_problem(client_id, "client id")),
            ("client_secret", oauth.key_problem(secret, "client secret")),
        )
        if problem is not None
    }
    if errors:
        raise Problem(
            "kernel.invalid_request", 422, "Some of what was sent isn't valid.", errors=errors
        )
    id_field, secret_field = f"{provider.id}_client_id", f"{provider.id}_client_secret"
    form = await settings.form(db, oauth.SECTION)
    await settings.save(
        db,
        oauth.SECTION,
        {id_field: client_id, secret_field: secret},
        version=form["version"],
        by=user.id,
        via="kernel.oauth",
        commit=False,
    )
    audit.record(
        db,
        request,
        "auth.oauth_keys_saved",
        "success",
        actor=user.id,
        details={"provider": provider.id},
    )
    await db.commit()
    return await _page(request, db)


@admin_router.delete("/admin/oauth/{provider}", status_code=204)
async def remove_keys(
    provider_id: _PROVIDER,
    request: Request,
    user: User = Depends(require_permission(MANAGE)),
    _: User = Depends(require_recent_auth()),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Forget the saved pair: the host's variables, if any, are used again."""
    provider = _kernel_provider(provider_id)
    id_field, secret_field = f"{provider.id}_client_id", f"{provider.id}_client_secret"
    form = await settings.form(db, oauth.SECTION)
    await settings.save(
        db,
        oauth.SECTION,
        {id_field: "", secret_field: ""},
        version=form["version"],
        by=user.id,
        via="kernel.oauth",
        commit=False,
    )
    audit.record(
        db,
        request,
        "auth.oauth_keys_removed",
        "success",
        actor=user.id,
        details={"provider": provider.id},
    )
    await db.commit()
    return Response(status_code=204)
