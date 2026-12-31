"""A stand-in for the rest of the internet (decision 0150), so no test asks it:
link-check's tests and the end-to-end server send what `kernel.outside` lets
through to `FakeOutside.transport`.

Every address answers 200, a picture's by its ending, until `answers` says
otherwise: another status, a move, another kind of thing, or an `error`, a site
that isn't there (`no_host`), doesn't connect (`refused`), has a certificate
that's run out (`certificate`) or never finishes (`slow`). Every request is kept
in `asked`, `HEAD https://…` say, so a test sees what was asked and nothing else was.
"""

from __future__ import annotations

import ssl
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict

from kernel import outside

_PICTURES = {".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp"}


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
        by_name = _PICTURES.get(PurePosixPath(request.url.path).suffix, "text/html; charset=utf-8")
        headers = {"content-type": says.kind or by_name}
        if says.to is not None:
            headers["location"] = says.to
        if says.cookie:
            headers["set-cookie"] = "seen=1"
        return httpx.Response(status, headers=headers)

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)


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
