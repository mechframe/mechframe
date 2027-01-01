"""A stand-in for the rest of the internet (decision 0150), so no test asks it:
link-check's tests and the end-to-end server send what `kernel.outside` lets
through to `FakeOutside.transport`.

Every address answers 200, a picture's by its ending, until `answers` says
otherwise: another status, a move, another kind of thing, or an `error`, a site
that isn't there (`no_host`), doesn't connect (`refused`), has a certificate
that's run out (`certificate`) or never finishes (`slow`). A page has a title and a
word on it unless `body` says what it says. An https address shows a certificate
that's good for `good_for` more days (`kernel.outside.certificate`). Every request is
kept in `asked`, `HEAD https://…` say, so a test sees what was asked and nothing else was.
"""

from __future__ import annotations

import ssl
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import PurePosixPath
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict

from kernel import clock, outside

_BY_NAME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".webp": "image/webp",
    ".js": "text/javascript",
    ".css": "text/css",
    ".xml": "application/xml",
}
_PAGE = "<!doctype html><title>A page</title><p>Words on it.</p>"


class Says(BaseModel):
    """What one address answers."""

    model_config = ConfigDict(extra="forbid")

    status: int = 200
    #: Where it moves to: `status` is a 302 unless it's given.
    to: str | None = None
    kind: str | None = None
    cookie: bool = False
    error: Literal["no_host", "refused", "certificate", "slow"] | None = None
    #: What it says to HEAD, for a site that gets that wrong.
    head: int | None = None
    #: The page, or anything else, as it's written.
    body: str | None = None
    #: The days left of its certificate, which was good for ninety.
    good_for: int = 60


@dataclass
class FakeOutside:
    answers: dict[str, Says] = field(default_factory=dict)
    asked: list[str] = field(default_factory=list)

    def forget(self) -> None:
        self.answers.clear()
        self.asked.clear()

    async def handle(self, request: httpx.Request) -> httpx.Response:
        address = str(request.url)
        self.asked.append(f"{request.method} {address}")
        says = self.answers.get(address, Says())
        if says.error is not None:
            raise _error(says.error)
        status = 302 if says.to is not None and says.status == 200 else says.status
        if request.method == "HEAD" and says.head is not None:
            status = says.head
        by_name = _BY_NAME.get(PurePosixPath(request.url.path).suffix, "text/html; charset=utf-8")
        headers = {"content-type": says.kind or by_name}
        if says.to is not None:
            headers["location"] = says.to
        if says.cookie:
            headers["set-cookie"] = "seen=1"
        page = _PAGE if headers["content-type"].startswith("text/html") else "{}"
        shown = {} if request.url.scheme != "https" else {"network_stream": _Stream(says.good_for)}
        return httpx.Response(
            status,
            headers=headers,
            text=page if says.body is None else says.body,
            extensions=shown,
        )

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)


class _Stream:
    """As much of a connection as says what certificate was shown."""

    def __init__(self, good_for: int) -> None:
        self.until = clock.now() + timedelta(days=good_for, minutes=1)

    def get_extra_info(self, name: str) -> _Stream | None:
        return self if name == "ssl_object" else None

    def getpeercert(self) -> dict[str, str]:
        def written(when: datetime) -> str:
            return f"{when:%b} {when.day:2} {when:%H:%M:%S %Y} GMT"

        return {
            "notBefore": written(self.until - timedelta(days=90)),
            "notAfter": written(self.until),
        }


def _error(which: str) -> httpx.TransportError:
    if which == "no_host":
        return outside.NoSuchHost()
    if which == "slow":
        return httpx.ReadTimeout("It never finished.")
    error = httpx.ConnectError("It didn't connect.")
    if which == "certificate":
        cause = ssl.SSLCertVerificationError(1, "certificate has expired")
        cause.verify_code = 10
        error.__cause__ = cause
    return error
