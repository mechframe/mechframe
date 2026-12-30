"""The server Playwright runs against (`npm run e2e`; playwright.config.ts).

    python -m harness.e2e

The harness with its test support (HARNESS_TEST_SUPPORT=1) and the built web
app (WEB_DIST, `npm run build` first), on a database of its own: it drops and
makes `mechframe_e2e` on TEST_DATABASE_URL's server at each start, so a run
stopped half-way is cleaned by the next, then migrates it and gives the site
a description, so the home page's parity test compares a paragraph as well as
the heading. A fresh SECRET_KEY each start; nothing here is a site's.

**The site is the address the browser opens**, `http://localhost:<port>`, so
the page's writes pass the origin check and a passkey's origin and relying
party match it (K4.5). An http or local SITE_URL is refused outside DEBUG,
so DEBUG is on; Chromium keeps a `__Host-` cookie from localhost, which it
counts as secure. **Rate limits are off**: the tests sign in side by side
from one address, and the contract suite checks every limit.

**Storage is on**, a bucket of moto's (`ThreadedMotoServer`, an S3 in this
process) behind **the site's own address**: the kernel's CSP lets a page
connect, load an image and play media only from an https origin or its own
(`security.public_origin`), and the bucket here is plain http. So
STORAGE_ENDPOINT_URL and STORAGE_PUBLIC_URL are `http://localhost:<port>`,
`BucketDoor` hands the two bucket paths on to moto, and a browser's PUT, an
image or a video's range request never leaves the page's origin. The CORS
policy a real bucket needs (decision 0080) is the owner's step at the store.

**A second one offers light and dark** (`E2E_BOTH_THEMES=1`, decision 0148), on
the next port and a database of its own: the same site whose `index.html` names
Machined Light's twin beside it, as `mechframe twin` writes it. The rest of the
tests see a site with one theme, so it can't be one site with both.
"""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import shutil
import sys
import tempfile
from collections.abc import Awaitable, Callable, MutableMapping
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit, urlunsplit

import asyncpg
from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parents[1]
NAME = "mechframe_e2e"
PORT = int(os.environ.get("E2E_PORT", "8765"))
SITE_NAME = "MechFrame test site"
DESCRIPTION = "A site built from MechFrame's modules, for the end-to-end tests."
#: Whether this is the site that offers light and dark, and what it's drawn in.
BOTH_THEMES = os.environ.get("E2E_BOTH_THEMES") == "1"
THEME, TWIN = "machined-light", "machined-dark"
#: The store's two buckets and its made-up keys, never anyone's.
PRIVATE_BUCKET = "e2e-private"
PUBLIC_BUCKET = "e2e-public"
STORAGE_KEY_ID = "e2e-access-key"
STORAGE_SECRET = "e2e-secret-key"  # noqa: S105 (made up: moto checks none)
#: How long an idle connection is kept, in seconds: longer than any run. At uvicorn's own 5, a
#: test that asks again after a pause of that length may find its connection just closed.
KEEP_ALIVE = 3600

Scope = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[MutableMapping[str, Any]]]
Send = Callable[[MutableMapping[str, Any]], Awaitable[None]]
#: What a hop doesn't pass on (RFC 9110 7.6.1), and a browser's own headers moto has no use for.
_HOP_BY_HOP = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
}
_NOT_SENT = _HOP_BY_HOP | {"host", "cookie", "origin", "referer", "accept-encoding"}


class BucketDoor:
    """The app with the two buckets' paths handed on to the store at `target`.

    Every other request, and the app's own start and stop, go to the app. The
    request's body is read whole and the answer sent whole: the files here are
    a few kilobytes, and a big one's part is 16 MB at most (decision 0115). A
    range request (a `<video>`'s) is answered as the
    store answers it, 206 and its `Content-Range` included."""

    def __init__(self, app: Callable[[Scope, Receive, Send], Awaitable[None]], target: str) -> None:
        self._app = app
        self._target = target.rstrip("/")
        self._prefixes = (f"/{PRIVATE_BUCKET}/", f"/{PUBLIC_BUCKET}/")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not str(scope["path"]).startswith(self._prefixes):
            await self._app(scope, receive, send)
            return
        import httpx

        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body += message.get("body", b"")
            if not message.get("more_body", False):
                break
        path = scope.get("raw_path")
        target = path.decode("latin-1") if path else quote(str(scope["path"]))
        query = scope["query_string"].decode("latin-1")
        headers = [
            (name.decode("latin-1"), value.decode("latin-1"))
            for name, value in scope["headers"]
            if name.decode("latin-1").lower() not in _NOT_SENT
        ]
        async with httpx.AsyncClient(timeout=60) as client:
            answer = await client.request(
                scope["method"],
                f"{self._target}{target}{'?' + query if query else ''}",
                headers=headers,
                content=bytes(body),
            )
        await send(
            {
                "type": "http.response.start",
                "status": answer.status_code,
                "headers": [
                    (name.encode("latin-1"), value.encode("latin-1"))
                    for name, value in answer.headers.items()
                    if name.lower() not in _HOP_BY_HOP
                ],
            }
        )
        await send({"type": "http.response.body", "body": answer.content})


def start_bucket() -> tuple[Any, str]:
    """moto's S3 on a free local port with the two buckets made; the server and its address."""
    import boto3
    from moto.server import ThreadedMotoServer

    server = ThreadedMotoServer(ip_address="127.0.0.1", port=0, verbose=False)
    server.start()
    host, port = server.get_host_and_port()
    address = f"http://{host}:{port}"
    client = boto3.client(
        "s3",
        endpoint_url=address,
        region_name="us-east-1",
        aws_access_key_id=STORAGE_KEY_ID,
        aws_secret_access_key=STORAGE_SECRET,
    )
    for bucket in (PRIVATE_BUCKET, PUBLIC_BUCKET):
        client.create_bucket(Bucket=bucket)
    # The public bucket is read by anyone, as R2's is at its custom domain (moto answers an
    # unsigned request only where a policy allows it); the private one only by signed link.
    client.put_bucket_policy(
        Bucket=PUBLIC_BUCKET,
        Policy=json.dumps(
            {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Principal": "*",
                        "Action": "s3:GetObject",
                        "Resource": f"arn:aws:s3:::{PUBLIC_BUCKET}/*",
                    }
                ],
            }
        ),
    )
    return server, address


def _plain(url: str) -> str:
    return url.replace("postgresql+asyncpg://", "postgresql://", 1)


async def fresh(admin_url: str, name: str = NAME) -> str:
    """The database `name`, dropped and made again; its URL."""
    admin = await asyncpg.connect(_plain(admin_url), timeout=5)
    try:
        await admin.execute(
            "SELECT pg_terminate_backend(pid, 5000) FROM pg_stat_activity"
            " WHERE datname = $1 AND usename = current_user AND pid <> pg_backend_pid()",
            name,
        )
        await admin.execute(f'DROP DATABASE IF EXISTS "{name}"')
        await admin.execute(f'CREATE DATABASE "{name}"')
    finally:
        await admin.close()
    return urlunsplit(urlsplit(_plain(admin_url))._replace(path=f"/{name}"))


async def describe(database_url: str) -> None:
    """Gives the site its description (the settings section kernel.site)."""
    from kernel import server_copy
    from kernel.db import Database
    from kernel.settings import settings

    database = Database(database_url)
    try:
        async with database.sessions() as db:
            form = await settings.form(db, server_copy.SECTION)
            await settings.save(
                db, server_copy.SECTION, {"description": DESCRIPTION}, version=form["version"]
            )
            await db.commit()
    finally:
        await database.dispose()


def with_both_themes(dist: Path, folder: Path, root: Path = ROOT) -> Path:
    """The built app copied to `folder`, its `<html>` naming both themes as `mechframe twin` does."""
    sys.path.insert(0, str(root / "cli"))  # the CLI is a package of its own, not the harness's
    from mechframe import twin

    copy = folder / "dist"
    shutil.copytree(dist, copy)
    css = [(root / "themes" / each / "tokens.css").read_text("utf-8") for each in (THEME, TWIN)]
    index = copy / "index.html"
    text = twin.in_index(index.read_text("utf-8"), THEME, twin.paired(THEME, css[0], TWIN, css[1]))
    index.write_text(text, encoding="utf-8")
    return copy


def serve(app: BucketDoor) -> None:
    import uvicorn

    uvicorn.run(
        app, host="127.0.0.1", port=PORT, log_level="warning", timeout_keep_alive=KEEP_ALIVE
    )


def main(root: Path = ROOT) -> int:
    admin_url = os.environ.get("TEST_DATABASE_URL")
    if not admin_url:
        print("Set TEST_DATABASE_URL to a Postgres server's admin URL.", file=sys.stderr)
        return 2
    dist = root / "harness" / "web" / "dist"
    if not (dist / "index.html").is_file():
        print("No built web app: run `npm run build` first.", file=sys.stderr)
        return 2
    kept = tempfile.TemporaryDirectory(prefix="mechframe-e2e-") if BOTH_THEMES else None
    if kept is not None:
        dist = with_both_themes(dist, Path(kept.name), root)
    database_url = asyncio.run(fresh(admin_url, f"{NAME}_both" if BOTH_THEMES else NAME))

    from harness.migrations import upgrade

    upgrade(database_url)
    os.environ.update(environment(dist))
    from harness.options import DISHES, DOCS, SWAP_PICKER
    from harness.testing import build_test_app

    store, address = start_bucket()
    try:
        # Registers the settings sections; no options for featured, whose specs make their own players.
        given = {"dishes": DISHES, "docs": DOCS, "swap-picker": SWAP_PICKER}
        app = build_test_app(database_url, env_file=False, options=given)
        asyncio.run(describe(database_url))
        serve(BucketDoor(app, address))
    finally:
        store.stop()
        if kept is not None:
            kept.cleanup()
    return 0


def environment(dist: Path, port: int = PORT) -> dict[str, str]:
    """The server's settings. Made up, as conftest.py's are. The app reads no
    .env (`env_file=False` in `main`), so a local one's keys, bucket or mail
    server never reach it; these also cover anything set in the shell. The
    bucket is moto's, behind the site's own address (see the docstring)."""
    return {
        "HARNESS_TEST_SUPPORT": "1",
        "SECRET_KEY": secrets.token_urlsafe(48),
        "ENCRYPTION_KEYS": Fernet.generate_key().decode(),
        "DEBUG": "true",
        "WEB_DIST": str(dist),
        "SITE_NAME": SITE_NAME,
        "SITE_URL": f"http://localhost:{port}",
        "RATE_LIMIT_ENABLED": "false",
        "MODULES": "*",
        "SENTRY_DSN": "",
        "CLIENT_IP_HEADER": "",
        "CORS_ORIGINS": "",
        "HSTS_MAX_AGE": "0",
        "ROBOTS_NOINDEX": "false",
        "JOBS_IN_WEB": "false",
        # The site's own address, which `BucketDoor` answers for (see the docstring).
        "STORAGE_ENDPOINT_URL": f"http://localhost:{port}",
        "STORAGE_ACCESS_KEY_ID": STORAGE_KEY_ID,
        "STORAGE_SECRET_ACCESS_KEY": STORAGE_SECRET,
        "STORAGE_BUCKET": PRIVATE_BUCKET,
        "STORAGE_PUBLIC_BUCKET": PUBLIC_BUCKET,
        "STORAGE_PUBLIC_URL": f"http://localhost:{port}/{PUBLIC_BUCKET}",
        "MAIL_FROM": "",
        "MAIL_FROM_NAME": "",
        "SMTP_HOST": "",
        "SMTP_USERNAME": "",
        "SMTP_PASSWORD": "",
        "RESEND_API_KEY": "",
    }


if __name__ == "__main__":
    raise SystemExit(main())
