"""The guard for addresses people type (`kernel.outside`, decision 0150): what it
refuses, however an address is written; that it connects where it looked, and
checks the certificate against the name; and that nothing of the site's goes
with it. The real connections are to servers of the test's own, on localhost,
where the test says what's public."""

from __future__ import annotations

import asyncio
import ipaddress
import socket
import ssl
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from kernel import outside

Asked = list[httpx.Request]

PRIVATE = [
    "10.0.0.1",
    "127.0.0.1",
    "0.0.0.0",  # noqa: S104
    "169.254.169.254",
    "172.16.0.1",
    "192.168.1.1",
    "100.64.0.1",
    "192.0.2.1",
    "198.18.0.1",
    "224.0.0.1",
    "240.0.0.1",
    "255.255.255.255",
    "::",
    "::1",
    "::127.0.0.1",
    "::ffff:127.0.0.1",
    "::ffff:169.254.169.254",
    "64:ff9b::7f00:1",
    "64:ff9b::a9fe:a9fe",
    "64:ff9b:1::1",
    "2001:db8::1",
    "2001:0:4136:e378:8000:63bf:3fff:fdd2",
    "2002:7f00:1::",
    "2002:808:808::",
    "5f00::1",
    "fd12::1",
    "fe80::1",
    "fec0::1",
    "ff02::1",
]
PUBLIC = ["8.8.8.8", "192.0.0.9", "2606:4700::1111", "::ffff:8.8.8.8", "64:ff9b::808:808"]


@pytest.fixture(autouse=True)
def the_guard_itself() -> Iterator[None]:
    """The harness's site, which the contract suite leaves up for the run, answers every
    outside address from memory: here the real client is the one that's tested."""
    before = outside.use(None)
    yield
    outside.use(before)


@pytest.mark.parametrize("address", PRIVATE)
def test_an_address_that_isn_t_the_internet_s(address: str) -> None:
    assert not outside.is_public(ipaddress.ip_address(address))


@pytest.mark.parametrize("address", PUBLIC)
def test_an_address_of_the_internet_s(address: str) -> None:
    assert outside.is_public(ipaddress.ip_address(address))


class Looked:
    """A lookup that answers what it's told, and remembers what it was asked."""

    def __init__(self, *addresses: str) -> None:
        self.addresses = [ipaddress.ip_address(each) for each in addresses]
        self.asked: list[tuple[str, int]] = []

    async def __call__(self, host: str, port: int) -> list[outside.Address]:
        self.asked.append((host, port))
        return list(self.addresses)


def _guarded(look_up: outside.Lookup, asked: Asked, status: int = 200) -> httpx.AsyncClient:
    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        return httpx.Response(status, headers={"Location": "http://inside.example/"})

    return httpx.AsyncClient(transport=outside.Guard(httpx.MockTransport(answer), look_up))


async def test_it_connects_where_it_looked_and_says_the_name() -> None:
    asked: Asked = []
    looked = Looked("93.184.215.14", "2606:4700::1111")
    async with _guarded(looked, asked) as http:
        answer = await http.get("https://Example.com./a?b=c")
    [request] = asked
    assert str(request.url) == "https://93.184.215.14/a?b=c"
    assert request.headers["Host"] == "example.com."
    assert request.extensions["sni_hostname"] == "example.com"
    assert looked.asked == [("example.com", 443)]  # once: the connection doesn't look again
    assert str(answer.url) == "https://example.com./a?b=c"


async def test_one_private_address_among_public_ones_refuses_them_all() -> None:
    asked: Asked = []
    async with _guarded(Looked("93.184.215.14", "10.0.0.5"), asked) as http:
        with pytest.raises(outside.Refused) as refused:
            await http.get("https://example.com/")
    assert (refused.value.why, asked) == ("private", [])


@pytest.mark.parametrize(
    ("address", "why"),
    [
        ("ftp://example.com/", "scheme"),
        ("http://example.com:6379/", "port"),
        ("http://example.com:443/", "port"),
        ("https://user:word@example.com/", "sign_in"),
        ("http://127.0.0.1/", "private"),
        ("http://[::1]/", "private"),
        ("http://2130706433/", "private"),  # 127.0.0.1 as one number
        ("http://0x7f.1/", "private"),
        ("http://localhost/", "private"),
        ("http://169.254.169.254/latest/meta-data/", "private"),
    ],
)
async def test_what_it_won_t_ask(address: str, why: str) -> None:
    """By the real lookup, which reads a number as an address."""
    async with outside.client() as http:
        with pytest.raises(outside.Refused) as refused:
            await http.get(address)
    assert refused.value.why == why


async def test_a_move_is_guarded_as_the_first_request_is() -> None:
    asked: Asked = []

    async def look_up(host: str, port: int) -> list[outside.Address]:
        inside = host == "inside.example"
        return [ipaddress.ip_address("10.0.0.5" if inside else "93.184.215.14")]

    async with _guarded(look_up, asked, status=302) as http:
        with pytest.raises(outside.Refused):
            await http.get("https://example.com/", follow_redirects=True)
    assert len(asked) == 1


async def test_a_name_nobody_has_and_one_that_couldn_t_be_looked_up(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    trouble = socket.gaierror(socket.EAI_NONAME, "Name or service not known")

    async def failing(*_: object, **__: object) -> None:
        raise trouble

    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", failing)
    async with outside.client() as http:
        with pytest.raises(outside.NoSuchHost):
            await http.get("https://no-such-site.example/")
        trouble = socket.gaierror(socket.EAI_AGAIN, "Try again")
        with pytest.raises(httpx.ConnectError) as again:
            await http.get("https://example.com/")
    assert not isinstance(again.value, outside.NoSuchHost)
    async with _guarded(Looked(), []) as http:
        with pytest.raises(outside.NoSuchHost):
            await http.get("https://example.com/")


async def test_a_slow_lookup_ends_with_the_time_to_connect() -> None:
    async def never(host: str, port: int) -> list[outside.Address]:
        await asyncio.sleep(60)
        return []

    async with _guarded(never, []) as http:
        with pytest.raises(httpx.ConnectTimeout):
            await http.get("https://example.com/", timeout=0.05)


async def test_the_next_address_is_tried_when_one_doesn_t_connect() -> None:
    asked: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.host)
        if len(asked) == 1:
            raise httpx.ConnectError("No route.")
        return httpx.Response(204)

    guard = outside.Guard(httpx.MockTransport(answer), Looked("2606:4700::1111", "8.8.8.8"))
    async with httpx.AsyncClient(transport=guard) as http:
        assert (await http.get("https://example.com/")).status_code == 204
    assert asked == ["2606:4700::1111", "8.8.8.8"]

    down = outside.Guard(
        httpx.MockTransport(lambda _: (_ for _ in ()).throw(httpx.ConnectError("No route."))),
        Looked("8.8.8.8"),
    )
    async with httpx.AsyncClient(transport=down) as http:
        with pytest.raises(httpx.ConnectError):
            await http.get("https://example.com/")


# --- a real connection ----------------------------------------------------------------------


@asynccontextmanager
async def _server(tls: ssl.SSLContext | None = None) -> AsyncIterator[tuple[int, list[bytes]]]:
    """An HTTP server on localhost that keeps what it's sent, sets a cookie, and
    leaves each connection open for another request."""
    heard: list[bytes] = []

    async def answer(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        with suppress(asyncio.IncompleteReadError, ConnectionError):
            while True:
                heard.append(await reader.readuntil(b"\r\n\r\n"))
                writer.write(
                    b"HTTP/1.1 200 OK\r\nSet-Cookie: a=b; Path=/\r\nContent-Length: 2\r\n\r\nok"
                )
                await writer.drain()
        writer.close()

    server = await asyncio.start_server(answer, "127.0.0.1", 0, ssl=tls)
    async with server:
        yield server.sockets[0].getsockname()[1], heard


@pytest.fixture
def _localhost_is_public(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(outside, "is_public", lambda _: True)
    # A proxy in the environment is the host's, for the host's own asking.
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9")
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")


@pytest.mark.usefixtures("_localhost_is_public")
async def test_nothing_of_the_site_s_goes_with_it(monkeypatch: pytest.MonkeyPatch) -> None:
    async with _server() as (port, heard):
        monkeypatch.setitem(outside._PORTS, "http", port)
        async with outside.client(user_agent="MechFrame link check") as http:
            for _ in range(2):
                assert (await http.get(f"http://localhost:{port}/a")).text == "ok"
            assert not http.cookies
    assert len(heard) == 2
    for each in heard:
        said = each.decode().lower()
        assert f"host: localhost:{port}" in said
        assert "user-agent: mechframe link check" in said
        assert "cookie" not in said
        assert "referer" not in said


def _certified(folder: Path, name: str) -> tuple[ssl.SSLContext, ssl.SSLContext]:
    """A server's side with a certificate for `name`, and a client's that trusts it."""
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    now = datetime.now(UTC)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(hours=1))
        .not_valid_after(now + timedelta(hours=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(name)]), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .sign(key, hashes.SHA256())
    )
    public = certificate.public_bytes(serialization.Encoding.PEM)
    private = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    (folder / "both.pem").write_bytes(private + public)
    server = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    server.load_cert_chain(folder / "both.pem")
    return server, ssl.create_default_context(cadata=public.decode())


@pytest.mark.usefixtures("_localhost_is_public")
async def test_the_certificate_is_checked_against_the_name(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Two names at one address, over one server that would take both requests on
    one connection: the second's certificate is still asked for, and refused."""
    tls, trusted = _certified(tmp_path, "good.example")
    async with _server(tls) as (port, _):
        monkeypatch.setitem(outside._PORTS, "https", port)
        guard = outside.Guard(outside._connects(2, trusted), Looked("127.0.0.1"))
        async with httpx.AsyncClient(transport=guard, trust_env=False) as http:
            assert (await http.get(f"https://good.example:{port}/")).text == "ok"
            with pytest.raises(httpx.ConnectError, match="certificate"):
                await http.get(f"https://bad.example:{port}/")


@pytest.mark.usefixtures("_localhost_is_public")
async def test_how_long_a_site_s_certificate_is_good_for(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Read off the connection while the answer is open. Plain http has none."""
    tls, trusted = _certified(tmp_path, "good.example")
    async with _server(tls) as (port, _):
        monkeypatch.setitem(outside._PORTS, "https", port)
        guard = outside.Guard(outside._connects(2, trusted), Looked("127.0.0.1"))
        async with (
            httpx.AsyncClient(transport=guard, trust_env=False) as http,
            http.stream("GET", f"https://good.example:{port}/") as answer,
        ):
            found = outside.certificate(answer)
    assert found is not None
    assert timedelta(minutes=59) < datetime.now(UTC) - found.since < timedelta(minutes=61)
    assert timedelta(minutes=59) < found.until - datetime.now(UTC) < timedelta(minutes=61)

    async with _server() as (port, _):
        monkeypatch.setitem(outside._PORTS, "http", port)
        async with (
            outside.client() as http,
            http.stream("GET", f"http://localhost:{port}/") as answer,
        ):
            assert outside.certificate(answer) is None
    assert outside.certificate(httpx.Response(200)) is None


def _refused(cause: Exception) -> httpx.ConnectError:
    error = httpx.ConnectError("It didn't connect.")
    error.__cause__ = cause
    return error


def test_a_certificate_a_browser_would_stop_at_is_told_from_the_rest() -> None:
    expired = ssl.SSLCertVerificationError(1, "certificate has expired")
    expired.verify_code = 10
    no_chain = ssl.SSLCertVerificationError(1, "unable to get local issuer certificate")
    no_chain.verify_code = 20
    assert outside.certificate_fault(_refused(expired)) == "bad"
    assert outside.certificate_fault(_refused(no_chain)) == "unclear"
    assert outside.certificate_fault(_refused(ssl.SSLError(1, "wrong version"))) == "unclear"
    assert outside.certificate_fault(_refused(ConnectionRefusedError())) is None
    assert outside.certificate_fault(outside.NoSuchHost()) is None


# --- the harness ------------------------------------------------------------------------------


async def test_a_transport_put_in_its_place_is_guarded_too() -> None:
    asked: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(str(request.url))
        return httpx.Response(200)

    before = outside.use(httpx.MockTransport(answer))
    try:
        async with outside.client() as http:
            await http.get("https://example.com/a")
            for refused in ("http://localhost/", "http://10.0.0.1/", "http://example.com:81/"):
                with pytest.raises(outside.Refused):
                    await http.get(refused)
    finally:
        outside.use(before)
    assert asked == ["https://example.com/a"]
