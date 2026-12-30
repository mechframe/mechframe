"""Fixtures for backups' tests: the migrated test database, and both stores as
one fake S3 (moto): the site's two buckets at one address and the second store
at another, set as a host's variables set them. Each test gets a second store
of its own, by a key of its own."""

from __future__ import annotations

import json
import os
import uuid
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from backups import seal, store
from backups.models import CopiedFile, Copy, Erased, Health
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import Database, clock, storage
from kernel.config import reset_config

#: The module's own version, as its manifest says it.
VERSION: str = json.loads(Path(__file__).parents[1].joinpath("module.json").read_text("utf-8"))[
    "version"
]
SITE_S3 = "https://r2.mechframe.test"
SECOND_S3 = "https://second.mechframe.test"
PRIVATE, PUBLIC, SECOND = "backups-private", "backups-public", "backups-second"
STORAGE = {
    "STORAGE_ENDPOINT_URL": SITE_S3,
    "STORAGE_ACCESS_KEY_ID": "backups-key-id-AKIA0000",
    "STORAGE_SECRET_ACCESS_KEY": "backups-secret-do-not-print",
    "STORAGE_BUCKET": PRIVATE,
    "STORAGE_PUBLIC_BUCKET": PUBLIC,
    "STORAGE_PUBLIC_URL": "https://files.mechframe.test",
}


def second_store() -> dict[str, str]:
    """The second store's variables, with a key of their own."""
    return {
        store.ENDPOINT: SECOND_S3,
        store.REGION: "",
        store.BUCKET: SECOND,
        store.KEY_ID: "second-key-id-AKIA1111",
        store.SECRET: "second-secret-do-not-print",
        store.SEAL_KEY: seal.new_key(),
    }


def install_test_app(migrated_url: str) -> None:
    from harness.testing import build_test_app

    before = os.environ.get("HARNESS_TEST_SUPPORT")
    os.environ["HARNESS_TEST_SUPPORT"] = "1"
    reset_config()
    try:
        build_test_app(migrated_url)
    finally:
        if before is None:
            os.environ.pop("HARNESS_TEST_SUPPORT", None)
        else:
            os.environ["HARNESS_TEST_SUPPORT"] = before
        reset_config()


@pytest.fixture(scope="session")
def installed(migrated_url: str) -> None:
    """The kernel knowing each module's settings, jobs and mails, as in a running site."""
    install_test_app(migrated_url)


@pytest.fixture
def buckets(monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    """Both stores, empty: the site's client, for looking at what's there."""
    from moto import mock_aws

    for name, value in {**STORAGE, **second_store()}.items():
        monkeypatch.setenv(name, value)
    reset_config()
    with mock_aws():
        client = storage._client(
            SITE_S3, "auto", STORAGE["STORAGE_ACCESS_KEY_ID"], STORAGE["STORAGE_SECRET_ACCESS_KEY"]
        )
        for name in (PRIVATE, PUBLIC, SECOND):
            client.create_bucket(
                Bucket=name, CreateBucketConfiguration={"LocationConstraint": "auto"}
            )
        yield client
    monkeypatch.undo()
    reset_config()
    storage._client.cache_clear()
    store._client.cache_clear()
    clock.reset()


@pytest.fixture
def second(buckets: Any) -> store.Store:
    """The second store, as the variables name it."""
    return store.Store(store.place(os.environ))


@pytest_asyncio.fixture(loop_scope="session")
async def database(migrated_url: str) -> AsyncIterator[Database]:
    db = Database(migrated_url, pool_size=8, max_overflow=4)
    # The copies are the whole site's, not one test's: each test starts with none.
    async with db.sessions() as session:
        for model in (Copy, CopiedFile, Erased, Health):
            await session.execute(delete(model))
        await session.commit()
    yield db
    await db.dispose()


@pytest_asyncio.fixture(loop_scope="session")
async def db(database: Database) -> AsyncIterator[AsyncSession]:
    async with database.sessions() as session:
        yield session


def unique(prefix: str = "b") -> str:
    """A name no other test uses."""
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def names(client: Any, bucket: str = SECOND, prefix: str = "") -> list[str]:
    """Every key in a bucket, in order."""
    found: list[str] = []
    asked = {"Bucket": bucket, "Prefix": prefix}
    while True:
        answer = client.list_objects_v2(**asked)
        found += [each["Key"] for each in answer.get("Contents", [])]
        if not answer.get("IsTruncated"):
            return found
        asked["ContinuationToken"] = answer["NextContinuationToken"]
