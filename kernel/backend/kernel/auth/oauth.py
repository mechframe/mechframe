"""Signing in with an outside provider (SPEC.md 14.2 and 14.3; decision 0095;
`dev plans/contracts/k2-oauth.md`): the providers, their keys, the state a
sign-in carries through the provider, and the code's exchange with the ID
token's checks. The routes are in `oauth_routes.py`.

**Providers.** Google in step 9, Discord (decision 0112) and GitHub
(decision 0113) (`PROVIDERS`); Apple and Microsoft follow, each its own small change. A provider is on when it has a
client id and secret: a pair the owner saved in Settings → Sign-in (the
section `kernel.oauth`, its secret sealed) wins, else the host's
`OAUTH_<PROVIDER>_CLIENT_ID` and `_CLIENT_SECRET`, as the AI key does
(decision 0058). The harness adds its fake `test` provider with
`install_provider`; a site never has it.

**The state.** `start` keeps a row in `auth_token` (purpose `oauth_state`):
the state's keyed hash, 10 minutes, used once, with the provider, the `next`
path, the account a link is for, the keyed hash of the browser's
`__Host-mf_oauth` cookie, and the PKCE verifier and the nonce sealed
(`kernel.crypto`). `take_state` uses it up in one UPDATE that also matches
the provider and the browser, so a state that is unknown, used, expired,
another provider's or another browser's is refused and stays as it was.

**The exchange** is Authlib's (`AsyncOAuth2Client`): the authorization code
with the verifier (PKCE, S256), the client's secret sent as HTTP Basic. An
OpenID provider's ID token is checked by joserfc and Authlib's `CodeIDToken`
for its signature against the provider's published keys (RS256 only), its
issuer, audience, expiry and nonce, by the kernel's clock. Every call goes
through `use_transport`'s transport when one is set (the harness's fake), as
payments' calls to Stripe do (decision 0086); each waits `TIMEOUT_SECONDS`.
A provider that isn't OpenID (Discord, GitHub) gives no ID token: who signed in is
read from its own address for that (`userinfo_url`) with the access token
this exchange was given, server to server, so nothing the browser carried
can stand in for it; each such provider has its reader in `_READERS`.
A failure is a `Refused` with a short reason for the audit log, never the
provider's own words or a key.

No provider's access token is kept (14.2): no module needs one yet.
"""

from __future__ import annotations

import re
import secrets
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, cast

from authlib.integrations.httpx_client import AsyncOAuth2Client, OAuthError
from authlib.oidc.core import CodeIDToken
from joserfc import jwt
from joserfc.errors import InvalidKeyIdError, JoseError
from joserfc.jwk import KeySet
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import clock, crypto
from kernel.auth import tokens
from kernel.auth.hashing import keyed_hash
from kernel.auth.models import Token
from kernel.config import KernelConfig
from kernel.settings import settings

#: The settings section holding the keys saved in Settings → Sign-in.
SECTION = "kernel.oauth"
PURPOSE = "oauth_state"
LIFETIME = timedelta(minutes=10)
#: The cookie binding a state to the browser that started it.
COOKIE = "__Host-mf_oauth"
TIMEOUT_SECONDS = 15
#: How long a provider's published keys are kept before they're read again.
KEYS_KEPT = timedelta(hours=1)
#: What an ID token may be signed with: every provider here signs with RS256.
ID_TOKEN_ALGORITHMS = ("RS256",)
#: A state and the browser cookie are `secrets.token_urlsafe(32)`.
_TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
_PATH_SAFE = re.compile(r"[^\x00-\x20\\\x7f]*")
MAX_NEXT = 2000


@dataclass(frozen=True)
class Provider:
    """An outside sign-in, as the kernel speaks to it."""

    id: str
    name: str
    openid: bool
    authorize_url: str
    token_url: str
    #: The values an ID token's `iss` may hold (Google writes either), for an
    #: OpenID provider; empty for one that isn't.
    issuers: tuple[str, ...]
    jwks_uri: str | None
    userinfo_url: str | None
    scopes: tuple[str, ...]
    #: How the client proves itself at `token_url`: HTTP Basic, or its id and
    #: secret in the form's body (GitHub).
    token_auth: str = "client_secret_basic"  # noqa: S105 - a method's name


GOOGLE = Provider(
    id="google",
    name="Google",
    openid=True,
    authorize_url="https://accounts.google.com/o/oauth2/v2/auth",
    token_url="https://oauth2.googleapis.com/token",  # noqa: S106 - an address, not a secret
    issuers=("https://accounts.google.com", "accounts.google.com"),
    jwks_uri="https://www.googleapis.com/oauth2/v3/certs",
    userinfo_url=None,
    scopes=("openid", "email", "profile"),
)

DISCORD = Provider(
    id="discord",
    name="Discord",
    # Discord publishes an OpenID document, but its docs name no ID token's
    # claims: who signed in is read from `/users/@me`, as they document it.
    openid=False,
    authorize_url="https://discord.com/oauth2/authorize",
    token_url="https://discord.com/api/oauth2/token",  # noqa: S106 - an address, not a secret
    issuers=(),
    jwks_uri=None,
    userinfo_url="https://discord.com/api/v10/users/@me",
    scopes=("identify", "email"),
)

GITHUB = Provider(
    id="github",
    name="GitHub",
    # An OAuth app: no ID token. Who signed in is `/user`; the address is
    # the verified primary one of `/user/emails` (SPEC 14.3).
    openid=False,
    authorize_url="https://github.com/login/oauth/authorize",
    token_url="https://github.com/login/oauth/access_token",  # noqa: S106 - an address, not a secret
    issuers=(),
    jwks_uri=None,
    userinfo_url="https://api.github.com/user",
    scopes=("user:email",),
    token_auth="client_secret_post",  # noqa: S106 - a method's name
)

#: The providers a site can switch on, by id, in the order the pages list them.
PROVIDERS: dict[str, Provider] = {GOOGLE.id: GOOGLE, DISCORD.id: DISCORD, GITHUB.id: GITHUB}


@dataclass(frozen=True)
class Keys:
    client_id: str
    client_secret: str = field(repr=False)


class Refused(Exception):
    """The provider's answer can't sign anyone in. `reason` is the kernel's
    own word for the audit log."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


# --- the keys ----------------------------------------------------------------------------

MAX_CLIENT_ID = 300
MAX_SECRET = 300
_KEY_TEXT = re.compile(r"[\x21-\x7e]{8,300}")


def key_problem(value: str, what: str) -> str | None:
    """Why a pasted client id or secret can't be one, or None if it could be.
    The message never repeats the value."""
    if any(character.isspace() for character in value):
        return f"A {what} has no spaces or line breaks in it. Copy it again from the provider."
    if _KEY_TEXT.fullmatch(value) is None:
        return f"That isn't a {what}: copy the whole value from the provider's console."
    return None


class OAuthSettings(BaseModel):
    """The section `kernel.oauth`: each provider's client id and secret, as
    the owner saved them in Settings → Sign-in. Only that page's route saves
    them (`OWN_ROUTE`)."""

    model_config = ConfigDict(strict=True, extra="forbid")

    google_client_id: str = Field(default="", max_length=MAX_CLIENT_ID)
    google_client_secret: SecretStr | None = None
    discord_client_id: str = Field(default="", max_length=MAX_CLIENT_ID)
    discord_client_secret: SecretStr | None = None
    github_client_id: str = Field(default="", max_length=MAX_CLIENT_ID)
    github_client_secret: SecretStr | None = None

    @field_validator("google_client_id", "discord_client_id", "github_client_id")
    @classmethod
    def _could_be_an_id(cls, value: str) -> str:
        if value and (problem := key_problem(value, "client id")) is not None:
            raise ValueError(problem)
        return value

    @field_validator("google_client_secret", "discord_client_secret", "github_client_secret")
    @classmethod
    def _could_be_a_secret(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None and (
            problem := key_problem(value.get_secret_value(), "client secret")
        ):
            raise ValueError(problem)
        return value


#: What the Settings form is told for each field: only Settings → Sign-in saves them.
KEYS_ROUTE = "Save a provider's keys in Settings → Sign-in."
OWN_ROUTE = dict.fromkeys(OAuthSettings.model_fields, KEYS_ROUTE)


def _fields(provider_id: str) -> tuple[str, str]:
    return f"{provider_id}_client_id", f"{provider_id}_client_secret"


@dataclass
class _Installed:
    #: The host's keys, by provider id, from the config.
    host: dict[str, Keys] = field(default_factory=dict)
    #: Providers outside `PROVIDERS` with keys of their own: the harness's fake.
    extra: dict[str, tuple[Provider, Keys]] = field(default_factory=dict)
    #: Tests and the harness hand in an httpx2 transport; None is the real network.
    transport: Any = None
    #: Each provider's published keys, by address, and when they were read.
    key_sets: dict[str, tuple[KeySet, datetime]] = field(default_factory=dict)


_installed = _Installed()


def install(config: KernelConfig) -> None:
    """The host's keys, from the config (`create_app`)."""
    _installed.host.clear()
    for provider in PROVIDERS.values():
        client_id = str(getattr(config, f"oauth_{provider.id}_client_id", "")).strip()
        secret = getattr(config, f"oauth_{provider.id}_client_secret", SecretStr(""))
        client_secret = secret.get_secret_value().strip()
        if (
            client_id
            and client_secret
            and key_problem(client_id, "client id") is None
            and key_problem(client_secret, "client secret") is None
        ):
            _installed.host[provider.id] = Keys(client_id, client_secret)


Installed = tuple[Provider, Keys]


def install_provider(provider: Provider, keys: Keys) -> Installed | None:
    """A provider with keys of its own, on whatever the settings say: the
    harness's fake `test` provider. Never called by a site. Answers the one
    it replaces, for `restore_provider`."""
    if provider.id in PROVIDERS:
        raise ValueError(f"{provider.id!r} is one of the kernel's providers.")
    before = _installed.extra.get(provider.id)
    _installed.extra[provider.id] = (provider, keys)
    return before


def restore_provider(provider_id: str, before: Installed | None) -> None:
    """Put back what `install_provider` replaced: a test's teardown."""
    if before is None:
        _installed.extra.pop(provider_id, None)
    else:
        _installed.extra[provider_id] = before


def use_transport(transport: Any) -> Any:
    """Every call to a provider goes through `transport` (an httpx2 one) from
    now on: the harness's fake. Answers the one it replaces, and forgets the
    published keys read through the old one."""
    before = _installed.transport
    _installed.transport = transport
    _installed.key_sets.clear()
    return before


async def _saved(db: AsyncSession) -> OAuthSettings | None:
    """The saved keys opened, or None when a secret can't be (ENCRYPTION_KEYS
    changed): then no saved pair is used, and the page says so."""
    try:
        return cast(OAuthSettings, await settings.for_module(db, SECTION))
    except crypto.SealError:
        return None


@dataclass(frozen=True)
class KeyState:
    """Where a provider's keys come from, without opening a secret."""

    source: str  # "settings", "environment" or "none"
    client_id: str
    unreadable: bool


async def key_state(db: AsyncSession, provider: Provider) -> KeyState:
    form = await settings.form(db, SECTION)
    id_field, secret_field = _fields(provider.id)
    saved_id = str(form["values"].get(id_field) or "")
    unreadable = False
    if saved_id and form["values"][secret_field]["kept"]:
        if await _saved(db) is not None:
            return KeyState("settings", saved_id, unreadable=False)
        unreadable = True  # keys_of passes it over, as the pair sign-in uses (CodeRabbit on #235)
    host = _installed.host.get(provider.id)
    if host is not None:
        return KeyState("environment", host.client_id, unreadable=unreadable)
    return KeyState("none", "", unreadable=unreadable)


async def keys_of(db: AsyncSession, provider_id: str) -> tuple[Provider, Keys] | None:
    """The provider and its keys when it's on: a saved pair, else the host's."""
    if provider_id in _installed.extra:
        return _installed.extra[provider_id]
    provider = PROVIDERS.get(provider_id)
    if provider is None:
        return None
    id_field, secret_field = _fields(provider.id)
    saved = await _saved(db)
    if saved is not None:
        client_id = cast(str, getattr(saved, id_field))
        secret = cast(SecretStr | None, getattr(saved, secret_field))
        if client_id and secret is not None:
            return provider, Keys(client_id, secret.get_secret_value())
    host = _installed.host.get(provider.id)
    return (provider, host) if host is not None else None


def provider_name(provider_id: str) -> str:
    """A provider's name for people, its id for one no longer known."""
    provider = PROVIDERS.get(provider_id) or _installed.extra.get(provider_id, (None,))[0]
    return provider.name if provider is not None else provider_id


async def providers_on(db: AsyncSession) -> list[Provider]:
    """The providers switched on, in `PROVIDERS`' order, then the harness's."""
    found = []
    for provider_id in [*PROVIDERS, *_installed.extra]:
        on = await keys_of(db, provider_id)
        if on is not None:
            found.append(on[0])
    return found


def redirect_uri(config: KernelConfig, provider: Provider) -> str:
    """Exactly `SITE_URL` + the callback's path: the address registered with
    the provider, and the only one a sign-in sends."""
    return f"{config.site_url.strip().rstrip('/')}/api/auth/oauth/{provider.id}/callback"


# --- where a sign-in goes after ------------------------------------------------------------


def safe_next(value: str | None) -> str:
    """`value` when it's a path on this site, else `/`: one leading slash,
    not two, no backslash, no space or control character."""
    if not value or len(value) > MAX_NEXT:
        return "/"
    if not value.startswith("/") or value.startswith("//"):
        return "/"
    if _PATH_SAFE.fullmatch(value) is None:
        return "/"
    return value


# --- the state -----------------------------------------------------------------------------


def new_token() -> str:
    return secrets.token_urlsafe(32)


def plausible(value: str | None) -> bool:
    return value is not None and _TOKEN.fullmatch(value) is not None


def browser_hash(cookie: str) -> str:
    return keyed_hash("oauth_browser", cookie)


@dataclass(frozen=True)
class State:
    """What `start` kept beside a state, opened."""

    provider: str
    next: str
    #: The account a link is for; None for a sign-in.
    link_user_id: uuid.UUID | None
    verifier: str = field(repr=False)
    nonce: str = field(repr=False)


async def keep_state(
    db: AsyncSession,
    provider: Provider,
    *,
    cookie: str,
    next_path: str,
    link_user_id: uuid.UUID | None,
) -> tuple[str, str, str]:
    """A new state for this browser: `(state, verifier, nonce)`. The caller commits."""
    state, verifier, nonce = new_token(), secrets.token_urlsafe(48), new_token()
    now = clock.now()
    db.add(
        Token(
            purpose=PURPOSE,
            token_hash=tokens.token_hash(PURPOSE, state),
            user_id=link_user_id,
            data={
                "provider": provider.id,
                "next": next_path,
                "link_user_id": str(link_user_id) if link_user_id is not None else None,
                "browser": browser_hash(cookie),
                "verifier": crypto.seal(verifier),
                "nonce": crypto.seal(nonce),
            },
            created_at=now,
            expires_at=now + LIFETIME,
        )
    )
    await db.flush()
    return state, verifier, nonce


async def take_state(
    db: AsyncSession, provider_id: str, state: str | None, cookie: str | None
) -> State | None:
    """Use up a live state of `provider_id` started in this browser, or None
    for any other (never issued, used, expired, another provider's or another
    browser's), which stays as it was. One UPDATE, so two callbacks holding
    it can't both have it. The caller commits."""
    if not plausible(state) or not plausible(cookie):
        return None
    now = clock.now()
    row = (
        await db.execute(
            update(Token)
            .where(
                Token.purpose == PURPOSE,
                Token.token_hash == tokens.token_hash(PURPOSE, cast(str, state)),
                Token.used_at.is_(None),
                Token.expires_at > now,
                Token.data["provider"].astext == provider_id,
                Token.data["browser"].astext == browser_hash(cast(str, cookie)),
            )
            .values(used_at=now)
            .returning(Token.data, Token.user_id)
            .execution_options(synchronize_session=False)
        )
    ).first()
    if row is None:
        return None
    data = dict(row.data or {})
    try:
        verifier, nonce = crypto.open(data["verifier"]), crypto.open(data["nonce"])
    except (crypto.SealError, KeyError, TypeError):
        return None
    return State(
        provider=provider_id,
        next=safe_next(data.get("next")),
        link_user_id=row.user_id,
        verifier=verifier,
        nonce=nonce,
    )


# --- the provider's side ---------------------------------------------------------------


def _client(provider: Provider, keys: Keys, redirect: str) -> AsyncOAuth2Client:
    extra: dict[str, Any] = {"timeout": TIMEOUT_SECONDS}
    if _installed.transport is not None:
        extra["transport"] = _installed.transport
    return AsyncOAuth2Client(
        client_id=keys.client_id,
        client_secret=keys.client_secret,
        scope=" ".join(provider.scopes),
        redirect_uri=redirect,
        code_challenge_method="S256",
        token_endpoint_auth_method=provider.token_auth,
        **extra,
    )


def authorize_url(
    provider: Provider, keys: Keys, redirect: str, *, state: str, verifier: str, nonce: str
) -> str:
    """The provider's authorize address for this sign-in: the code flow with
    PKCE (S256), the state and, for an OpenID provider, the nonce."""
    client = _client(provider, keys, redirect)
    extra = {"nonce": nonce} if provider.openid else {}
    url, _ = client.create_authorization_url(
        provider.authorize_url, state=state, code_verifier=verifier, **extra
    )
    return cast(str, url)


@dataclass(frozen=True)
class Claims:
    """Who the provider says signed in."""

    subject: str
    email: str | None
    email_verified: bool
    name: str | None


async def _key_set(client: AsyncOAuth2Client, uri: str, *, fresh: bool) -> KeySet:
    kept = _installed.key_sets.get(uri)
    if kept is not None and not fresh and clock.now() - kept[1] < KEYS_KEPT:
        return kept[0]
    try:
        response = await client.get(uri, timeout=TIMEOUT_SECONDS)
    except Exception as error:  # the network: a failure to show, not a 500 (Codex on #235)
        raise Refused(f"keys_failed:{type(error).__name__}") from None
    if response.status_code != 200:
        raise Refused("keys_unreadable")
    try:
        key_set = KeySet.import_key_set(response.json())
    except (JoseError, ValueError, TypeError, KeyError):
        raise Refused("keys_unreadable") from None
    _installed.key_sets[uri] = (key_set, clock.now())
    return key_set


async def _id_token_claims(
    client: AsyncOAuth2Client, provider: Provider, keys: Keys, id_token: str, nonce: str
) -> dict[str, Any]:
    if provider.jwks_uri is None:
        raise Refused("no_keys")
    try:
        try:
            decoded = jwt.decode(
                id_token,
                await _key_set(client, provider.jwks_uri, fresh=False),
                algorithms=list(ID_TOKEN_ALGORITHMS),
            )
        except InvalidKeyIdError:
            # The provider may have rotated its keys since they were read.
            decoded = jwt.decode(
                id_token,
                await _key_set(client, provider.jwks_uri, fresh=True),
                algorithms=list(ID_TOKEN_ALGORITHMS),
            )
    except JoseError:
        raise Refused("id_token_signature") from None
    claims = CodeIDToken(
        decoded.claims,
        decoded.header,
        options={
            "iss": {"essential": True, "values": list(provider.issuers)},
            "aud": {"essential": True, "value": keys.client_id},
            "sub": {"essential": True},
        },
        params={"nonce": nonce, "client_id": keys.client_id},
    )
    try:
        claims.validate(now=int(clock.now().timestamp()), leeway=0)
    except JoseError as error:
        raise Refused(f"id_token_{getattr(error, 'claim', None) or 'claims'}") from None
    return dict(claims)


async def exchange(
    provider: Provider, keys: Keys, redirect: str, *, code: str, verifier: str, nonce: str
) -> Claims:
    """The code exchanged with the verifier, and who signed in: Refused when
    the provider refuses or its answer doesn't hold up."""
    async with _client(provider, keys, redirect) as client:
        try:
            token = await client.fetch_token(
                provider.token_url,
                grant_type="authorization_code",
                code=code,
                code_verifier=verifier,
            )
        except OAuthError:
            raise Refused("code_refused") from None
        except Exception as error:  # the network, or an answer that isn't a token
            raise Refused(f"token_failed:{type(error).__name__}") from None
        if not provider.openid:
            reader = _READERS.get(provider.id)
            if reader is None:
                raise Refused("not_openid")
            return await reader(client, provider)
        id_token = token.get("id_token")
        if not isinstance(id_token, str) or not id_token:
            raise Refused("no_id_token")
        found = await _id_token_claims(client, provider, keys, id_token, nonce)
    subject = found.get("sub")
    if not isinstance(subject, str) or not subject or len(subject) > 255:
        raise Refused("id_token_sub")
    email = _email(found.get("email"))
    verified = found.get("email_verified")
    # Google writes a boolean; some providers write the word.
    is_verified = verified is True or (isinstance(verified, str) and verified == "true")
    return Claims(
        subject=subject,
        email=email,
        email_verified=bool(email) and is_verified,
        name=_name(found.get("name")),
    )


def _email(value: Any) -> str | None:
    return value.strip() if isinstance(value, str) and 3 <= len(value.strip()) <= 320 else None


def _name(value: Any) -> str | None:
    return value.strip()[:120] if isinstance(value, str) and value.strip() else None


async def _read(
    client: AsyncOAuth2Client,
    url: str | None,
    what: str,
    headers: dict[str, str] | None = None,
    params: dict[str, int] | None = None,
) -> Any:
    """The provider's JSON answer at `url`, read with the access token the
    exchange just gave (the client holds it and sends it as a bearer). A
    refusal's reason starts with `what`: `user` for who signed in."""
    if url is None:
        raise Refused(f"no_{what}_address")
    try:
        response = await client.get(url, headers=headers, params=params, timeout=TIMEOUT_SECONDS)
    except Exception as error:  # the network: a failure to show, not a 500
        raise Refused(f"{what}_failed:{type(error).__name__}") from None
    if response.status_code != 200:
        raise Refused(f"{what}_refused")
    try:
        return response.json()
    except ValueError:
        raise Refused(f"{what}_unreadable") from None


#: A Discord id: a snowflake, a 64-bit number written in digits.
_DISCORD_ID = re.compile(r"[0-9]{1,20}")


async def _discord(client: AsyncOAuth2Client, provider: Provider) -> Claims:
    """Who signed in with Discord, from `/users/@me` with the `identify` and
    `email` scopes: its `id`; its `email`, verified only when `verified` is
    JSON's true (an account made with a phone alone has none); its
    `global_name`, else its `username`."""
    found = await _read(client, provider.userinfo_url, "user")
    if not isinstance(found, dict):
        raise Refused("user_unreadable")
    subject = found.get("id")
    if not isinstance(subject, str) or _DISCORD_ID.fullmatch(subject) is None:
        raise Refused("user_id")
    email = _email(found.get("email"))
    return Claims(
        subject=subject,
        email=email,
        email_verified=bool(email) and found.get("verified") is True,
        name=_name(found.get("global_name")) or _name(found.get("username")),
    )


#: Where GitHub lists an account's addresses (the `user:email` scope), and the
#: REST API's version every read asks for, with its media type.
GITHUB_EMAILS = "https://api.github.com/user/emails"
GITHUB_API_VERSION = "2026-03-10"
_GITHUB_HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": GITHUB_API_VERSION,
}
#: A GitHub id is a positive 64-bit integer.
_GITHUB_MAX_ID = 2**63 - 1
#: `/user/emails` comes in pages, 30 unless asked, 100 at most. They're read
#: 100 at a time until the primary address is found, ten pages at most.
GITHUB_EMAILS_PER_PAGE = 100
GITHUB_EMAILS_PAGES = 10


async def _github_primary(client: AsyncOAuth2Client) -> dict[str, Any] | None:
    """The entry of `/user/emails` marked primary, read page by page: a page
    shorter than a full one is the last."""
    for page in range(1, GITHUB_EMAILS_PAGES + 1):
        listed = await _read(
            client,
            GITHUB_EMAILS,
            "emails",
            _GITHUB_HEADERS,
            {"per_page": GITHUB_EMAILS_PER_PAGE, "page": page},
        )
        if not isinstance(listed, list):
            raise Refused("emails_unreadable")
        for each in listed:
            if isinstance(each, dict) and each.get("primary") is True:
                return each
        if len(listed) < GITHUB_EMAILS_PER_PAGE:
            return None
    return None


async def _github(client: AsyncOAuth2Client, provider: Provider) -> Claims:
    """Who signed in with GitHub: `/user`'s `id` (a number, kept as digits)
    and its `name`, else its `login`; and the address, only the one
    `/user/emails` marks primary, verified only when GitHub says `verified`
    is true (SPEC 14.3): `/user`'s own `email` is the public one, which
    proves nothing, and no other address in the list counts."""
    found = await _read(client, provider.userinfo_url, "user", _GITHUB_HEADERS)
    if not isinstance(found, dict):
        raise Refused("user_unreadable")
    subject = found.get("id")
    if type(subject) is not int or not 0 < subject <= _GITHUB_MAX_ID:
        raise Refused("user_id")
    primary = await _github_primary(client)
    email = _email(primary.get("email")) if primary is not None else None
    return Claims(
        subject=str(subject),
        email=email,
        email_verified=bool(email) and primary is not None and primary.get("verified") is True,
        name=_name(found.get("name")) or _name(found.get("login")),
    )


#: How each provider that isn't OpenID says who signed in.
_READERS: dict[str, Callable[[AsyncOAuth2Client, Provider], Awaitable[Claims]]] = {
    DISCORD.id: _discord,
    GITHUB.id: _github,
}
