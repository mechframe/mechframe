"""A copy's manifest (`dev plans/contracts/backups.md` §2, step 4): the last
thing written, so a folder without one isn't a copy. It says when the copy was
made, by what, the migration heads, each table's rows, and the size and hash
of what's beside it, signed with the site's key: a manifest changed by hand is
refused. Nothing in it is about a person, and nothing in it is secret.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import AsyncGenerator, AsyncIterator, Mapping
from contextlib import aclosing
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from backups import seal
from backups.store import Store, opened

FORMAT = 1
COPIES = "copies/"
_PURPOSE = "manifest"
#: A manifest of some hundred tables is a few KB.
MOST = 4 * 1024 * 1024


class ManifestRefused(Exception):
    """A manifest that isn't the one written. Its text is for a person."""


@dataclass(frozen=True)
class Manifest:
    #: The copy's name, which is its folder's.
    name: str
    #: The instant the database was read at.
    made_at: datetime
    kernel: str
    modules: Mapping[str, str]
    #: Postgres's major version.
    postgres: int
    heads: tuple[str, ...]
    tables: Mapping[str, int]
    #: What the database took on disk: what a test needs.
    database_bytes: int
    #: The sealed copy's size and hash.
    bytes: int
    sha256: str

    def as_json(self) -> dict[str, Any]:
        return {
            "format": FORMAT,
            "name": self.name,
            "made_at": self.made_at.isoformat(),
            "kernel": self.kernel,
            "modules": dict(self.modules),
            "postgres": self.postgres,
            "heads": list(self.heads),
            "tables": dict(self.tables),
            "database_bytes": self.database_bytes,
            "bytes": self.bytes,
            "sha256": self.sha256,
        }


def database_name(name: str) -> str:
    """Where the copy called `name` keeps the database."""
    return f"{COPIES}{name}/database"


def manifest_name(name: str) -> str:
    return f"{COPIES}{name}/manifest.json"


def _plain(content: Mapping[str, Any]) -> bytes:
    """The one way to write it, so the signature is of what's read."""
    return json.dumps(content, sort_keys=True, separators=(",", ":")).encode("utf-8")


async def write(store: Store, manifest: Manifest) -> None:
    content = manifest.as_json()
    signed = {**content, "signature": seal.sign(store.key, _PURPOSE, _plain(content))}
    await store.put(
        manifest_name(manifest.name), json.dumps(signed, indent=2, sort_keys=True).encode("utf-8")
    )


async def read(store: Store, name: str) -> Manifest | None:
    """The copy called `name`; None if there's no such copy. `ManifestRefused`
    for one changed since it was written, or another copy's."""
    data = await store.get(manifest_name(name), most=MOST)
    if data is None:
        return None
    refused = ManifestRefused(
        f"{name}'s manifest isn't the one written with it: it was changed, or damaged."
    )
    try:
        content = json.loads(data)
        signature = content.pop("signature")
        genuine = isinstance(signature, str) and seal.signed(
            store.key, _PURPOSE, _plain(content), signature
        )
    except (ValueError, KeyError, AttributeError, TypeError):
        raise refused from None
    if not genuine or content.get("name") != name:
        raise refused
    if content["format"] != FORMAT:
        raise ManifestRefused(f"{name} was made by a newer backups module than this site's.")
    return Manifest(
        name=name,
        made_at=datetime.fromisoformat(content["made_at"]),
        kernel=content["kernel"],
        modules=content["modules"],
        postgres=content["postgres"],
        heads=tuple(content["heads"]),
        tables=content["tables"],
        database_bytes=content["database_bytes"],
        bytes=content["bytes"],
        sha256=content["sha256"],
    )


async def content(store: Store, manifest: Manifest) -> AsyncGenerator[bytes]:
    """The database the copy holds, as `dump.dump` made it, a piece at a time.
    `seal.SealError` when it can't be opened, and `ManifestRefused`, before the
    end is given, when it isn't the one the manifest was written for."""
    whole = hashlib.sha256()
    size = 0

    def seen(data: bytes) -> None:
        nonlocal size
        whole.update(data)
        size += len(data)

    async with aclosing(opened(store, database_name(manifest.name), seen=seen)) as pieces:
        async for data in pieces:
            yield data
    if (size, whole.hexdigest()) != (manifest.bytes, manifest.sha256):
        raise ManifestRefused(f"{manifest.name} isn't the copy its manifest was written for.")


async def folders(store: Store) -> AsyncIterator[tuple[str, list[str]]]:
    """Every copy's folder, oldest first, with what's in it; one without a
    manifest among them, still being made or left by a try that died."""
    held: tuple[str, list[str]] | None = None
    async for each in store.names(COPIES):
        name, _, inside = each.name.removeprefix(COPIES).partition("/")
        if held is None or held[0] != name:
            if held is not None:
                yield held
            held = (name, [])
        held[1].append(inside)
    if held is not None:
        yield held


async def names(store: Store) -> list[str]:
    """The copies in the store, newest first."""
    found = [name async for name, inside in folders(store) if "manifest.json" in inside]
    return found[::-1]
