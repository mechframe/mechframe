"""harness.e2e, the server Playwright runs against, and the workflows that run
it: a database of its own made fresh each start with the site's description,
the refusals before anything starts, CI's lint and types for the Playwright
files, and e2e.yml on every pull request that touches code (the owner,
2026-12-01, reversing 2026-11-18's "never on a pull request")."""

from __future__ import annotations

import asyncio
import re
import uuid
from pathlib import Path
from typing import Any

import asyncpg
import pytest

from harness import e2e
from harness.migrations import upgrade
from kernel import server_copy
from kernel.db import Database
from kernel.settings import settings

ROOT = Path(__file__).resolve().parents[1]

#: The settings a half setup in .env would trip over.
MAIL_AND_STORAGE = (
    "MAIL_FROM",
    "MAIL_FROM_NAME",
    "SMTP_HOST",
    "SMTP_USERNAME",
    "SMTP_PASSWORD",
    "RESEND_API_KEY",
    "STORAGE_ENDPOINT_URL",
    "STORAGE_ACCESS_KEY_ID",
    "STORAGE_SECRET_ACCESS_KEY",
    "STORAGE_BUCKET",
    "STORAGE_PUBLIC_BUCKET",
    "STORAGE_PUBLIC_URL",
)


def test_it_refuses_to_start_without_a_database_server(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TEST_DATABASE_URL", raising=False)
    assert e2e.main() == 2


def test_it_refuses_to_start_without_a_built_app(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("TEST_DATABASE_URL", "postgresql://nobody@localhost:1/postgres")
    assert e2e.main(root=tmp_path) == 2


def test_its_app_never_reads_a_local_env_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A .env with half a storage or mail setup in it would stop the server
    starting, whatever the launcher blanks (cubic on #79), so it reads none."""
    from harness.testing import build_test_app

    # Only the .env below may hold mail or storage settings: none from the shell
    # (cubic on #79).
    for name in MAIL_AND_STORAGE:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text(
        "STORAGE_PUBLIC_BUCKET=public\nMAIL_FROM=site@mechframe.test\n", "utf-8"
    )
    monkeypatch.setenv("HARNESS_TEST_SUPPORT", "1")
    url = "postgresql://nobody@localhost:1/none"
    with pytest.raises(RuntimeError, match="Refusing to start"):
        build_test_app(url)
    assert build_test_app(url, env_file=False) is not None


def test_its_site_is_the_address_the_browser_opens(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The page's writes pass the origin check and a passkey's ceremony its
    origin and relying party, at the address Playwright opens (K4.5)."""
    from kernel.auth.ceremonies import relying_party
    from kernel.config import KernelConfig

    for name, value in e2e.environment(tmp_path, port=8799).items():
        monkeypatch.setenv(name, value)
    config = KernelConfig(_env_file=None)  # type: ignore[call-arg]
    assert config.site_url == "http://localhost:8799"
    party = relying_party(config)
    assert (party.id, party.origins) == ("localhost", ("http://localhost:8799",))
    assert config.rate_limit_enabled is False


def test_it_never_drops_an_idle_connection_in_a_run(monkeypatch: pytest.MonkeyPatch) -> None:
    """uvicorn closes a connection that's been idle for 5 seconds, and a test that asks
    again just then loses its request (ECONNRESET, on #291's comments spec)."""
    started: dict[str, Any] = {}
    monkeypatch.setattr("uvicorn.run", lambda app, **options: started.update(options, app=app))
    door = e2e.BucketDoor(object(), "http://127.0.0.1:1")  # type: ignore[arg-type]
    e2e.serve(door)
    assert (started["app"], started["host"], started["port"]) == (door, "127.0.0.1", e2e.PORT)
    workflow = (e2e.ROOT / ".github" / "workflows" / "e2e.yml").read_text("utf-8")
    minutes = max(int(found) for found in re.findall(r"timeout-minutes: (\d+)", workflow))
    assert started["timeout_keep_alive"] >= minutes * 60


async def test_its_database_is_made_fresh_with_the_sites_description(server_url: str) -> None:
    settings.register(server_copy.SECTION, server_copy.SiteSettings)  # as the server's app does
    name = f"mechframe_e2e_test_{uuid.uuid4().hex[:8]}"
    url = await e2e.fresh(server_url, name)
    admin = await asyncpg.connect(e2e._plain(server_url))
    try:
        stale = await asyncpg.connect(url)
        await stale.execute("CREATE TABLE left_behind (id int)")
        await stale.close()
        url = await e2e.fresh(server_url, name)  # a second start: dropped and made again
        await asyncio.to_thread(upgrade, url)
        await e2e.describe(url)
        database = Database(url)
        try:
            async with database.sessions() as db:
                saved = await settings.for_module(db, server_copy.SECTION)
        finally:
            await database.dispose()
        assert getattr(saved, "description", None) == e2e.DESCRIPTION
        fresh = await asyncpg.connect(url)
        try:
            assert await fresh.fetchval("SELECT to_regclass('left_behind')") is None
        finally:
            await fresh.close()
    finally:
        await admin.execute(
            "SELECT pg_terminate_backend(pid, 5000) FROM pg_stat_activity"
            " WHERE datname = $1 AND usename = current_user AND pid <> pg_backend_pid()",
            name,
        )
        await admin.execute(f'DROP DATABASE IF EXISTS "{name}"')
        await admin.close()


def _filter(name: str) -> re.Pattern[str]:
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text("utf-8")
    match = re.search(rf"^\s*{name}=\$\(any '([^']+)'\)", workflow, re.MULTILINE)
    assert match, f"ci.yml has no {name} filter"
    return re.compile(match.group(1))


@pytest.mark.parametrize("path", ["kernel/tests/e2e/parity.spec.ts", "playwright.config.ts"])
def test_a_change_to_the_playwright_files_runs_the_web_jobs_lint_and_types(path: str) -> None:
    assert _filter("web").search(path)


def test_the_end_to_end_tests_run_on_each_pull_request_that_touches_code() -> None:
    """The owner, 2026-12-01: the changed modules' specs locally, the whole suite in CI on
    every PR, free on this public repo. Not again on `main` after a fast-forward landing of
    the head it passed; the site smoke run stays on `main`, weekly and by hand."""
    workflow = (ROOT / ".github" / "workflows" / "e2e.yml").read_text("utf-8")
    triggers = workflow.split("\non:", 1)[1].split("\npermissions:", 1)[0]
    assert all(
        trigger in triggers
        for trigger in ("pull_request:", "push:", "schedule:", "workflow_dispatch:")
    )
    # A docs-only PR has nothing for Playwright to see.
    assert "paths-ignore:" in triggers
    assert '"docs/**"' in triggers
    jobs = workflow.split("\njobs:", 1)[1]
    e2e_job, smoke_job = jobs.split("\n  site-smoke:", 1)
    assert "if: github.event_name != 'push'" in e2e_job
    assert "if: github.event_name != 'pull_request'" in smoke_job
