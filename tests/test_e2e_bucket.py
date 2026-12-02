"""The e2e server's bucket (`harness.e2e`): moto's S3 behind the site's own address.

The kernel's CSP lets a page connect, load an image and play media only from
an https origin or its own, so the browser tests' bucket, plain http, is
reached at the site's address: `BucketDoor` hands the two bucket paths on to
moto. These tests start the door as the e2e server does, in a uvicorn thread
of this process, and use it as a browser and the kernel's storage would.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
import requests
import uvicorn

from harness import e2e
from kernel import storage
from kernel.config import KernelConfig, reset_config, storage_missing, storage_problems


async def _app(scope: dict[str, Any], receive: Any, send: Any) -> None:
    """Stands in for the site: answers 200 and its own words to any request."""
    if scope["type"] == "lifespan":
        while True:
            message = await receive()
            if message["type"] == "lifespan.startup":
                await send({"type": "lifespan.startup.complete"})
            elif message["type"] == "lifespan.shutdown":
                await send({"type": "lifespan.shutdown.complete"})
                return
    await send(
        {
            "type": "http.response.start",
            "status": 200,
            "headers": [(b"content-type", b"text/plain")],
        }
    )
    await send({"type": "http.response.body", "body": b"the site"})


async def _call(method: str, url: str, **kwargs: Any) -> httpx.Response:
    """One request, as a browser makes it: no cookies, no signature."""
    async with httpx.AsyncClient(timeout=10) as client:
        return await client.request(method, url, **kwargs)


@pytest.fixture(scope="module")
def door() -> Iterator[str]:
    """The site's address with the buckets behind it: moto, the door and a stand-in site."""
    store, address = e2e.start_bucket()
    server = uvicorn.Server(
        uvicorn.Config(e2e.BucketDoor(_app, address), host="127.0.0.1", port=0, log_level="warning")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 15
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.05)
    assert server.started, "the door's server didn't start"
    port = server.servers[0].sockets[0].getsockname()[1]
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=15)
    store.stop()


@pytest.fixture
def stored(door: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """kernel.storage set as the e2e server sets it, at the door's address."""
    for name, value in e2e.environment(e2e.ROOT, port=int(door.rsplit(":", 1)[1])).items():
        if name.startswith("STORAGE_"):
            monkeypatch.setenv(name, value.replace("localhost", "127.0.0.1"))
    reset_config()
    storage._client.cache_clear()
    yield door
    reset_config()
    storage._client.cache_clear()


def test_the_e2e_servers_storage_is_set_at_the_sites_own_address(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Nothing is blank or half set, and the store's origin is the site's: the one origin
    the CSP's connect-src, img-src and media-src all allow."""
    values = e2e.environment(e2e.ROOT, port=8799)
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    config = KernelConfig(_env_file=None)  # type: ignore[call-arg]
    assert storage_missing(config) == []
    assert storage_problems(config) == []
    assert values["STORAGE_ENDPOINT_URL"] == values["SITE_URL"] == "http://localhost:8799"
    assert values["STORAGE_PUBLIC_URL"] == "http://localhost:8799/e2e-public"
    assert values["STORAGE_BUCKET"] != values["STORAGE_PUBLIC_BUCKET"]


def test_other_requests_go_to_the_site(door: str) -> None:
    for path in ("/", "/api/kernel/health", "/e2e-private", "/e2e-publicity/x"):
        answer = requests.get(f"{door}{path}", timeout=10)
        assert (answer.status_code, answer.text) == (200, "the site"), path


async def test_the_kernels_storage_works_through_the_door(stored: str) -> None:
    """A file put and read back, in both buckets, as the app does it."""
    await storage.put("e2e/private.bin", b"private bytes", content_type="application/octet-stream")
    fetched = await storage.get("e2e/private.bin")
    assert fetched is not None
    assert fetched.data == b"private bytes"
    await storage.put(
        "e2e/public.txt", b"hello public world", content_type="text/plain", public=True
    )
    # Anyone's GET, no signature, at the public address a page uses; and a range, as a <video> asks.
    address = storage.public_url("e2e/public.txt")
    assert address.startswith(f"{stored}/e2e-public/")
    whole = await _call("GET", address)
    assert (whole.status_code, whole.content) == (200, b"hello public world")
    part = await _call("GET", address, headers={"Range": "bytes=6-11"})
    assert (part.status_code, part.content) == (206, b"public")
    assert part.headers["Content-Range"] == "bytes 6-11/18"
    assert whole.headers["Content-Length"] == "18"
    assert whole.headers["Accept-Ranges"] == "bytes"
    assert (await _call("GET", storage.public_url("e2e/missing.txt"))).status_code == 404


async def test_a_browsers_signed_put_lands_through_the_door(stored: str) -> None:
    """The browser's side of kernel.uploads: a PUT to the signed address, its headers as
    the ticket gives them, and the copy `finish` makes on the store's side."""
    link = await storage.signed_put(
        "e2e/uploads/ticket", content_type="video/webm", size=11, public=True, filename="clip.webm"
    )
    assert link.url.startswith(f"{stored}/e2e-public/")
    sent = await _call("PUT", link.url, content=b"not a video", headers=link.headers)
    assert sent.status_code == 200
    landed = await storage.head("e2e/uploads/ticket", public=True)
    assert landed is not None
    assert (landed.size, landed.content_type) == (11, "video/webm")
    await storage.copy("e2e/uploads/ticket", "e2e/kept.webm", public=True)
    kept = await _call("GET", storage.public_url("e2e/kept.webm"))
    assert (kept.status_code, kept.content) == (200, b"not a video")
    await storage.delete("e2e/kept.webm", public=True)
    assert (await _call("GET", storage.public_url("e2e/kept.webm"))).status_code == 404
