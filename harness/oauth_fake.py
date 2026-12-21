"""A stand-in for an OpenID Connect provider (decision 0095), so no suite asks
Google: the kernel's sign-in with a provider, its contract cases and the
end-to-end server all speak to `FakeOAuth`, the harness's `test` provider,
through `kernel.auth.oauth.use_transport`. `FakeDiscord` and `FakeGitHub`, at
the end, stand in for the kernel's own `discord` and `github` providers
(decisions 0112 and 0113), which aren't OpenID, at their own addresses.

It has its own RSA key, published at `JWKS` as a provider publishes its
keys, and answers `TOKEN` as an authorization server does: the code, the
PKCE verifier against the challenge the authorize request carried, the
client's id and secret (HTTP Basic) and the redirect address it was sent,
then an ID token signed with its key, for the nonce that request carried.
A code works once.

**A code comes two ways.** The authorize page (`page`, at
`/api/_test/oauth/authorize` on the site, where a browser can reach it) asks
who to sign in as and sends the browser back with a code bound to that
request. The contract suite, which speaks HTTP and can't sign in at a page,
asks `POST /api/_test/oauth/grant` for a code first, then starts and calls
back without visiting the page; the harness shows the fake each start's
redirect (`saw_authorize`), as the browser's visit would, and the code binds
at the token endpoint to the request whose challenge its verifier answers.

**Spoiling the next ID token.** A test sets `spoil` (`iss`, `aud`, `exp`,
`nonce`, `alg: "none"` or `key: "other"`) and the next token issued carries
it, so the kernel's checks are seen to refuse each.
"""

from __future__ import annotations

import base64
import html
import json
import secrets
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs, unquote, urlencode, urlsplit

import httpx2
from authlib.oauth2.rfc7636 import create_s256_code_challenge
from joserfc import jwt
from joserfc.jwk import KeySet, RSAKey

from kernel import clock
from kernel.auth import oauth
from kernel.auth.oauth import Keys, Provider

HOST = "https://oauth.test"
ISSUER = HOST
TOKEN = f"{HOST}/token"
JWKS = f"{HOST}/jwks"
CLIENT_ID = "mechframe-harness-client"
#: Not a secret: the fake's own, so the token endpoint has one to check.
CLIENT_SECRET = "harness-client-secret-0000"  # noqa: S105 - the fake's own, never a real one
#: How long an ID token lasts, in seconds.
TOKEN_LIFE = 600


@dataclass(frozen=True)
class Authorization:
    """An authorize request as the provider saw it."""

    client_id: str
    redirect_uri: str
    state: str
    nonce: str
    challenge: str


@dataclass
class Grant:
    subject: str
    email: str | None
    email_verified: bool
    name: str | None = None
    #: The request the person approved on the page; None for a grant made
    #: beforehand (`/api/_test/oauth/grant`), bound at the token endpoint.
    bound: Authorization | None = None
    used: bool = False


def _new_key(kid: str) -> RSAKey:
    return RSAKey.generate_key(2048, parameters={"kid": kid, "use": "sig", "alg": "RS256"})


@dataclass
class FakeOAuth:
    site_url: str
    key: RSAKey = field(default_factory=lambda: _new_key("harness-1"))
    #: A key the provider doesn't publish, for a token signed by someone else.
    other_key: RSAKey = field(default_factory=lambda: _new_key("harness-1"))
    authorizations: dict[str, Authorization] = field(default_factory=dict)
    grants: dict[str, Grant] = field(default_factory=dict)
    #: What the next ID token carries instead (see the module's docstring).
    spoil: dict[str, Any] = field(default_factory=dict)
    #: Every request the kernel sent the provider, as "METHOD url".
    asked: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.transport = httpx2.MockTransport(self._answer)

    @property
    def provider(self) -> Provider:
        return Provider(
            id="test",
            name="Test provider",
            openid=True,
            authorize_url=f"{self.site_url.rstrip('/')}/api/_test/oauth/authorize",
            token_url=TOKEN,
            issuers=(ISSUER,),
            jwks_uri=JWKS,
            userinfo_url=None,
            scopes=("openid", "email", "profile"),
        )

    @property
    def keys(self) -> Keys:
        return Keys(CLIENT_ID, CLIENT_SECRET)

    def forget(self) -> None:
        """As new: no requests seen, no codes, nothing spoiled."""
        self.authorizations.clear()
        self.grants.clear()
        self.spoil.clear()
        self.asked.clear()

    # --- the authorize side ----------------------------------------------------------

    def grant(
        self, subject: str, email: str | None, email_verified: bool, name: str | None = None
    ) -> str:
        """A code for this person, made before any authorize request."""
        code = secrets.token_urlsafe(24)
        self.grants[code] = Grant(subject, email, email_verified, name)
        return code

    def saw_authorize(self, url: str) -> Authorization | None:
        """The provider sees an authorize request: kept by its challenge."""
        query = {name: values[0] for name, values in parse_qs(urlsplit(url).query).items()}
        if query.get("response_type") != "code" or query.get("code_challenge_method") != "S256":
            return None
        try:
            seen = Authorization(
                client_id=query["client_id"],
                redirect_uri=query["redirect_uri"],
                state=query["state"],
                nonce=query.get("nonce", ""),
                challenge=query["code_challenge"],
            )
        except KeyError:
            return None
        self.authorizations[seen.challenge] = seen
        return seen

    def page(self, url: str) -> str:
        """The authorize page: who to sign in as, then back to the site."""
        seen = self.saw_authorize(url)
        if seen is None:
            return "<!doctype html><title>Test provider</title><p>Not an authorize request.</p>"
        hidden = html.escape(seen.challenge, quote=True)
        return (
            "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            "<title>Test provider</title></head><body><main>"
            "<h1>Sign in to the test provider</h1>"
            "<form method='post' action='/api/_test/oauth/authorize'>"
            f"<input type='hidden' name='challenge' value='{hidden}'>"
            "<p><label>Subject <input name='subject' required></label></p>"
            "<p><label>Email <input name='email' type='email'></label></p>"
            "<p><label><input name='email_verified' type='checkbox' value='1'> "
            "The provider has verified this email</label></p>"
            "<p><label>Name <input name='name'></label></p>"
            "<button type='submit'>Continue</button>"
            "</form></main></body></html>"
        )

    def approve(
        self,
        challenge: str,
        subject: str,
        email: str | None,
        email_verified: bool,
        name: str | None = None,
    ) -> str | None:
        """The page's answer: the redirect back to the site, with a code bound
        to the request, or None when no such request was seen."""
        seen = self.authorizations.get(challenge)
        if seen is None:
            return None
        code = secrets.token_urlsafe(24)
        self.grants[code] = Grant(subject, email, email_verified, name, bound=seen)
        return f"{seen.redirect_uri}?{urlencode({'code': code, 'state': seen.state})}"

    # --- the server-to-server side ----------------------------------------------------

    def _answer(self, request: httpx2.Request) -> httpx2.Response:
        url = str(request.url.copy_with(query=None))
        self.asked.append(f"{request.method} {url}")
        if request.method == "GET" and url == JWKS:
            return httpx2.Response(200, json=KeySet([self.key]).as_dict(private=False))
        if request.method == "POST" and url == TOKEN:
            return self._token(request)
        return httpx2.Response(404, json={"error": "not_found"})

    def _client_ok(self, request: httpx2.Request) -> bool:
        header = request.headers.get("authorization", "")
        if not header.startswith("Basic "):
            return False
        try:
            client_id, _, secret = base64.b64decode(header[6:]).decode("latin-1").partition(":")
        except (ValueError, UnicodeDecodeError):
            return False
        return (unquote(client_id), unquote(secret)) == (CLIENT_ID, CLIENT_SECRET)

    def _token(self, request: httpx2.Request) -> httpx2.Response:
        sent = {name: values[0] for name, values in parse_qs(request.content.decode()).items()}
        if not self._client_ok(request):
            return httpx2.Response(401, json={"error": "invalid_client"})
        if sent.get("grant_type") != "authorization_code":
            return httpx2.Response(400, json={"error": "unsupported_grant_type"})
        grant = self.grants.get(sent.get("code", ""))
        verifier = sent.get("code_verifier", "")
        if grant is None or grant.used or not verifier:
            return httpx2.Response(400, json={"error": "invalid_grant"})
        challenge = create_s256_code_challenge(verifier)
        seen = grant.bound or self.authorizations.get(challenge)
        if (
            seen is None
            or seen.challenge != challenge
            or seen.client_id != CLIENT_ID
            or sent.get("redirect_uri") != seen.redirect_uri
        ):
            return httpx2.Response(400, json={"error": "invalid_grant"})
        grant.used = True
        return httpx2.Response(200, json=self._token_body(grant, seen))

    def _token_body(self, grant: Grant, seen: Authorization) -> dict[str, Any]:
        return {
            "access_token": secrets.token_urlsafe(24),
            "token_type": "Bearer",
            "expires_in": 3600,
            "scope": "openid email profile",
            "id_token": self._id_token(grant, seen),
        }

    def _id_token(self, grant: Grant, seen: Authorization) -> str:
        now = int(clock.now().timestamp())
        claims: dict[str, Any] = {
            "iss": ISSUER,
            "sub": grant.subject,
            "aud": CLIENT_ID,
            "iat": now,
            "exp": now + TOKEN_LIFE,
            "nonce": seen.nonce,
            "email_verified": grant.email_verified,
        }
        if grant.email is not None:
            claims["email"] = grant.email
        if grant.name is not None:
            claims["name"] = grant.name
        spoil, self.spoil = dict(self.spoil), {}
        alg, key = spoil.pop("alg", "RS256"), spoil.pop("key", "own")
        claims.update(spoil)
        if alg == "none":

            def part(value: dict[str, Any]) -> str:
                raw = json.dumps(value, separators=(",", ":")).encode()
                return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

            return f"{part({'alg': 'none', 'kid': self.key.kid})}.{part(claims)}."
        signer = self.other_key if key == "other" else self.key
        return jwt.encode({"alg": "RS256", "kid": signer.kid}, claims, signer)


#: Discord's documented addresses, written here, not read from the kernel, so
#: a wrong address in `oauth.DISCORD` fails the tests: its token endpoint, and
#: where it answers who signed in for the access token it gave.
DISCORD_TOKEN = "https://discord.com/api/oauth2/token"  # noqa: S105 - an address, not a secret
DISCORD_ME = "https://discord.com/api/v10/users/@me"


@dataclass
class FakeDiscord(FakeOAuth):
    """Discord as the kernel's `discord` provider speaks to it (decision 0112):
    the same authorize request and code exchange, but no ID token, and
    `/users/@me` read with the access token the exchange gave, as Discord
    answers it with the `identify` and `email` scopes. The site switches
    Discord on with this fake's own `CLIENT_ID` and `CLIENT_SECRET` as its
    host keys. A subject here is a Discord id: digits.

    `user_answer` replaces the next `/users/@me` answer, `(status, body)`, so
    a test sees the kernel refuse an answer that doesn't hold up; a `bytes`
    body is sent as it is, not as JSON."""

    #: Each access token given, and the grant it was given for.
    given: dict[str, Grant] = field(default_factory=dict)
    user_answer: tuple[int, Any] | None = None
    #: The `Authorization` header of each `/users/@me` read.
    bearers: list[str] = field(default_factory=list)

    @property
    def provider(self) -> Provider:
        return oauth.PROVIDERS["discord"]

    def forget(self) -> None:
        super().forget()
        self.given.clear()
        self.bearers.clear()
        self.user_answer = None

    def _answer(self, request: httpx2.Request) -> httpx2.Response:
        url = str(request.url.copy_with(query=None))
        self.asked.append(f"{request.method} {url}")
        if request.method == "POST" and url == DISCORD_TOKEN:
            return self._token(request)
        if request.method == "GET" and url == DISCORD_ME:
            return self._me(request)
        return httpx2.Response(404, json={"error": "not_found"})

    def _token_body(self, grant: Grant, seen: Authorization) -> dict[str, Any]:
        access = secrets.token_urlsafe(24)
        self.given[access] = grant
        return {
            "access_token": access,
            "token_type": "Bearer",
            "expires_in": 604800,
            "refresh_token": secrets.token_urlsafe(24),
            "scope": "identify email",
        }

    def _me(self, request: httpx2.Request) -> httpx2.Response:
        header = request.headers.get("authorization", "")
        self.bearers.append(header)
        answer, self.user_answer = self.user_answer, None
        if answer is not None:
            status, body = answer
            if isinstance(body, bytes):
                return httpx2.Response(status, content=body)
            return httpx2.Response(status, json=body)
        grant = (
            self.given.get(header.removeprefix("Bearer ")) if header.startswith("Bearer ") else None
        )
        if grant is None:
            return httpx2.Response(401, json={"message": "401: Unauthorized", "code": 0})
        return httpx2.Response(200, json=discord_user(grant))


def discord_user(grant: Grant) -> dict[str, Any]:
    """`/users/@me` for this person, as Discord writes it with the `email` scope."""
    return {
        "id": grant.subject,
        "username": "ada_lovelace",
        "global_name": grant.name,
        "discriminator": "0",
        "avatar": None,
        "mfa_enabled": False,
        "locale": "en-US",
        "flags": 0,
        "premium_type": 0,
        "public_flags": 0,
        "email": grant.email,
        "verified": grant.email_verified,
    }


#: GitHub's documented addresses for an OAuth app, written here, not read from
#: the kernel: the token endpoint, the account, and its addresses.
GITHUB_TOKEN = (
    "https://github.com/login/oauth/access_token"  # noqa: S105 - an address, not a secret
)
GITHUB_USER = "https://api.github.com/user"
GITHUB_EMAILS = "https://api.github.com/user/emails"


@dataclass
class FakeGitHub(FakeOAuth):
    """GitHub as the kernel's `github` provider speaks to it (decision 0113),
    as an OAuth app: the authorize request with PKCE; the code exchanged with
    the client's id and secret in the form's body, not HTTP Basic, answered
    as JSON only when the request asks for it (else form-encoded, as GitHub
    does); then `/user` and `/user/emails` read with the access token it
    gave. A subject here is GitHub's id, digits, sent by `/user` as a number.

    The grant's address is the account's one address, primary, verified as
    the grant says. `emails` replaces the `/user/emails` list, served in
    pages as GitHub does (`per_page`, 30 unless asked, at most 100; `page`,
    from 1), each page read kept in `emails_pages`. `user_answer` and
    `emails_answer` replace the next answer there, `(status, body)`, a
    `bytes` body sent as it is. `reads` keeps each read's address and
    headers. A refused code is GitHub's 200 with an `error`."""

    given: dict[str, Grant] = field(default_factory=dict)
    emails: list[Any] | None = None
    user_answer: tuple[int, Any] | None = None
    emails_answer: tuple[int, Any] | None = None
    reads: list[tuple[str, dict[str, str]]] = field(default_factory=list)
    emails_pages: list[tuple[int, int]] = field(default_factory=list)

    @property
    def provider(self) -> Provider:
        return oauth.PROVIDERS["github"]

    def forget(self) -> None:
        super().forget()
        self.given.clear()
        self.reads.clear()
        self.emails_pages.clear()
        self.emails = self.user_answer = self.emails_answer = None

    def _answer(self, request: httpx2.Request) -> httpx2.Response:
        url = str(request.url.copy_with(query=None))
        self.asked.append(f"{request.method} {url}")
        if request.method == "POST" and url == GITHUB_TOKEN:
            return self._github_token(request)
        if request.method == "GET" and url in (GITHUB_USER, GITHUB_EMAILS):
            self.reads.append((url, dict(request.headers)))
            return self._read(request, url)
        return httpx2.Response(404, json={"message": "Not Found"})

    def _client_ok(self, request: httpx2.Request) -> bool:
        """GitHub reads the client's id and secret from the form's body; a
        client that sends HTTP Basic as well is refused here, so the kernel
        is seen to send its keys GitHub's way alone."""
        if request.headers.get("authorization"):
            return False
        sent = {name: values[0] for name, values in parse_qs(request.content.decode()).items()}
        return (sent.get("client_id"), sent.get("client_secret")) == (CLIENT_ID, CLIENT_SECRET)

    def _github_token(self, request: httpx2.Request) -> httpx2.Response:
        answer = self._token(request)
        if answer.status_code != 200:
            # GitHub refuses a code or a client with 200 and an `error`.
            error = (
                "incorrect_client_credentials"
                if answer.status_code == 401
                else "bad_verification_code"
            )
            answer = httpx2.Response(200, json={"error": error, "error_description": "Refused."})
        if "application/json" in request.headers.get("accept", ""):
            return answer
        # Asked for nothing in particular: GitHub writes the answer as a form.
        return httpx2.Response(
            200,
            content=urlencode(answer.json()).encode(),
            headers={"content-type": "application/x-www-form-urlencoded"},
        )

    def _token_body(self, grant: Grant, seen: Authorization) -> dict[str, Any]:
        access = f"gho_{secrets.token_urlsafe(27)}"
        self.given[access] = grant
        return {"access_token": access, "token_type": "bearer", "scope": "user:email"}

    def _read(self, request: httpx2.Request, url: str) -> httpx2.Response:
        if url == GITHUB_USER:
            answer, self.user_answer = self.user_answer, None
        else:
            answer, self.emails_answer = self.emails_answer, None
        if answer is not None:
            status, body = answer
            if isinstance(body, bytes):
                return httpx2.Response(status, content=body)
            return httpx2.Response(status, json=body)
        header = request.headers.get("authorization", "")
        grant = (
            self.given.get(header.removeprefix("Bearer ")) if header.startswith("Bearer ") else None
        )
        if grant is None:
            return httpx2.Response(401, json={"message": "Bad credentials", "status": "401"})
        if url == GITHUB_USER:
            return httpx2.Response(200, json=github_user(grant))
        listed = self.emails if self.emails is not None else github_emails(grant)
        per_page = min(int(request.url.params.get("per_page", "30")), 100)
        page = int(request.url.params.get("page", "1"))
        self.emails_pages.append((page, per_page))
        return httpx2.Response(200, json=listed[(page - 1) * per_page : page * per_page])


def github_user(grant: Grant) -> dict[str, Any]:
    """`/user` for this person, as GitHub writes it: no address here counts."""
    return {
        "login": "octocat",
        "id": int(grant.subject),
        "node_id": "MDQ6VXNlcjE=",
        "type": "User",
        "site_admin": False,
        "name": grant.name,
        "email": None,
    }


def github_emails(grant: Grant) -> list[dict[str, Any]]:
    """`/user/emails` for this person: the grant's address, primary."""
    if grant.email is None:
        return []
    return [
        {
            "email": grant.email,
            "primary": True,
            "verified": grant.email_verified,
            "visibility": "private",
        }
    ]
