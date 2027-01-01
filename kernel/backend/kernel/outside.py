"""Asking an address a person typed (SPEC 7's SSRF guard, decision 0150).

A site that fetches whatever someone writes can be made to ask its own host's
insides: a cloud's metadata at 169.254.169.254, a database on the private
network, the site's own process on localhost. So a module that asks such an
address does it through `client` alone:

    async with outside.client() as http:
        async with http.stream("GET", address) as answer:
            ...

For each request, a move's next one included, the guard

- takes `http` on port 80 and `https` on port 443, with no name and password in
  the address;
- looks the host up once, and refuses it unless every address found is one of
  the public internet's, however it's written (an IPv4 address inside an IPv6
  one, a number in place of a name);
- connects to an address it looked up, not to the name again: a name that
  answers one thing to the check and another to the connection gets nowhere.
  The certificate is still checked against the name.

It follows no move by itself, uses no proxy, sends no cookie and keeps none.
What it won't ask raises `Refused`, whose `why` says which rule, and a name
nobody has raises `NoSuchHost`. Both are httpx's own kind of error, so code that
catches `httpx.HTTPError` is safe with either.

An answer is whatever a stranger chose to send, of any size: read no more of it
than you need (`stream`), and never show it as it is.

Two readings of a site's certificate, which a visitor's browser stops at
(decision 0165): `certificate(answer)`, how long the one behind an answer is
good for, and `certificate_fault(error)`, whether one is why there's no answer.
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
import ssl
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from http.cookiejar import CookieJar, DefaultCookiePolicy
from typing import Final, Literal

import httpx

#: Seconds for each step of a request: looking up, connecting, sending, reading.
TIMEOUT_SECONDS: Final = 10.0
#: How many of a host's addresses are tried when one doesn't connect.
_TRIED: Final = 3
_PORTS: Final = {"http": 80, "https": 443}
#: The IPv6 addresses handed out to the internet (RFC 4291).
_IPV6: Final = ipaddress.IPv6Network("2000::/3")
#: An IPv4 address behind NAT64 (RFC 6052), which a host with IPv6 alone is given.
_NAT64: Final = ipaddress.IPv6Network("64:ff9b::/96")
#: What a browser would stop at too (OpenSSL's codes): not valid yet, expired, signed
#: by nobody but itself, another site's. One whose chain is missing a part isn't
#: here: a browser fetches the part itself.
_BAD_CERTIFICATE: Final = {9, 10, 18, 62}
_NO_SUCH_NAME: Final = {socket.EAI_NONAME, getattr(socket, "EAI_NODATA", socket.EAI_NONAME)}

Why = Literal["scheme", "port", "sign_in", "private"]
Address = ipaddress.IPv4Address | ipaddress.IPv6Address
Lookup = Callable[[str, int], Awaitable[list[Address]]]


class Refused(httpx.RequestError):
    """The guard didn't ask. `why`: `scheme`, neither http nor https; `port`, not
    the scheme's own; `sign_in`, a name or a password in the address; `private`,
    a host that isn't on the public internet."""

    def __init__(self, why: Why) -> None:
        super().__init__(f"This address isn't one to ask ({why}).")
        self.why: Why = why


class NoSuchHost(httpx.ConnectError):
    """Nobody has the name."""

    def __init__(self) -> None:
        super().__init__("There's no such host.")


def is_public(address: Address) -> bool:
    """Whether an address is one of the public internet's, by what it reaches
    and not how it's written."""
    if isinstance(address, ipaddress.IPv6Address):
        inside = address.ipv4_mapped
        if inside is None and address in _NAT64:
            inside = ipaddress.IPv4Address(int(address) & 0xFFFFFFFF)
        if inside is not None:
            return is_public(inside)
        if address not in _IPV6 or address.sixtofour is not None or address.teredo is not None:
            return False
    return address.is_global and not address.is_multicast and not address.is_reserved


async def _look_up(host: str, port: int) -> list[Address]:
    try:
        found = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as error:
        if error.errno in _NO_SUCH_NAME:
            raise NoSuchHost from error
        raise httpx.ConnectError("The host's name couldn't be looked up.") from error
    except UnicodeError as error:  # a label that's empty or too long
        raise NoSuchHost from error
    # An IPv6 address of a link carries its interface (`fe80::1%eth0`).
    return list(
        dict.fromkeys(ipaddress.ip_address(str(each[4][0]).split("%")[0]) for each in found)
    )


@dataclass
class _Installed:
    transport: httpx.AsyncBaseTransport | None = None


_installed = _Installed()


def use(transport: httpx.AsyncBaseTransport | None) -> httpx.AsyncBaseTransport | None:
    """Every request that passes the guard goes to `transport` from now on, and no
    name is looked up: tests and the harness, where nothing leaves the machine.
    None is the real network. Answers the one it replaces."""
    before = _installed.transport
    _installed.transport = transport
    return before


@dataclass(frozen=True)
class Certificate:
    """When a site's certificate is good: from `since` until `until`."""

    since: datetime
    until: datetime


def certificate(answer: httpx.Response) -> Certificate | None:
    """The certificate the site that answered showed, read while the answer is open
    (`stream`). None over plain `http`, and for one that doesn't say when."""
    stream = answer.extensions.get("network_stream")
    shown = None if stream is None else stream.get_extra_info("ssl_object")
    found = (None if shown is None else shown.getpeercert()) or {}
    try:
        since, until = (
            datetime.fromtimestamp(ssl.cert_time_to_seconds(str(found[each])), UTC)
            for each in ("notBefore", "notAfter")
        )
    except (KeyError, ValueError):
        return None
    return Certificate(since, until)


def certificate_fault(error: BaseException) -> Literal["bad", "unclear"] | None:
    """Whether TLS is why a site didn't answer: `bad`, a certificate a browser would
    stop at too; `unclear`, anything else about TLS, which a browser may well get
    past; None when it's neither."""
    cause: BaseException | None = error
    while cause is not None:
        if isinstance(cause, ssl.SSLCertVerificationError):
            return "bad" if cause.verify_code in _BAD_CERTIFICATE else "unclear"
        if isinstance(cause, ssl.SSLError):
            return "unclear"
        cause = cause.__cause__ or cause.__context__
    return None


def _typed(host: str) -> Address | None:
    """A host that's an address already, or None for a name."""
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        return None


class Guard(httpx.AsyncBaseTransport):
    """The rules above, before a transport that connects. `client` is the way to one."""

    def __init__(self, inner: httpx.AsyncBaseTransport, look_up: Lookup = _look_up) -> None:
        self._inner = inner
        self._look_up = look_up

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        url = request.url
        host = url.raw_host.decode("ascii").rstrip(".")
        port = _PORTS.get(url.scheme)
        if port is None or not host:
            raise Refused("scheme")
        if url.port not in (None, port):
            raise Refused("port")
        if url.userinfo:
            raise Refused("sign_in")
        typed = _typed(host)
        if _installed.transport is not None:
            if host == "localhost" or (typed is not None and not is_public(typed)):
                raise Refused("private")
            return await _installed.transport.handle_async_request(request)
        limits = request.extensions.get("timeout", {})
        try:
            async with asyncio.timeout(limits.get("connect", TIMEOUT_SECONDS)):
                addresses = await self._look_up(host, port)
        except TimeoutError as error:
            raise httpx.ConnectTimeout("Looking the host up took too long.") from error
        if not addresses:
            raise NoSuchHost
        # One private address among public ones is a host that's trying it on.
        if not all(is_public(each) for each in addresses):
            raise Refused("private")
        failed: httpx.TransportError | None = None
        for address in addresses[:_TRIED]:
            try:
                return await self._inner.handle_async_request(self._to(request, address, host))
            except (httpx.ConnectError, httpx.ConnectTimeout) as error:
                failed = error
        raise failed or NoSuchHost()

    @staticmethod
    def _to(request: httpx.Request, address: Address, host: str) -> httpx.Request:
        """The same request to one address of its host. Its Host header is the
        name's already, and so is the certificate it asks for and is checked by."""
        return httpx.Request(
            request.method,
            request.url.copy_with(host=str(address)),
            headers=request.headers,
            stream=request.stream,
            extensions={**request.extensions, "sni_hostname": host},
        )

    async def aclose(self) -> None:
        await self._inner.aclose()


def _connects(at_once: int, verify: ssl.SSLContext | bool = True) -> httpx.AsyncHTTPTransport:
    """A transport that uses no connection twice. It knows a host by its address
    alone, so two at one address would share one, and the second's certificate
    would go unchecked."""
    limits = httpx.Limits(max_connections=at_once, max_keepalive_connections=0)
    return httpx.AsyncHTTPTransport(verify=verify, limits=limits, trust_env=False)


def client(
    *, timeout: float = TIMEOUT_SECONDS, user_agent: str = "MechFrame", at_once: int = 10
) -> httpx.AsyncClient:
    """An httpx client for addresses people typed, `at_once` of them at a time."""
    return httpx.AsyncClient(
        transport=Guard(_connects(at_once)),
        timeout=httpx.Timeout(timeout),
        headers={"User-Agent": user_agent},
        cookies=CookieJar(DefaultCookiePolicy(allowed_domains=[])),
        follow_redirects=False,
        trust_env=False,
    )
