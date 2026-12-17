"""Starts the Postgres this site's CI tests against (.github/workflows/ci.yml).

    python backend/tests/ci_postgres.py

A job's `services:` image comes from Docker Hub alone, before any step, and when Docker Hub turns
GitHub's machines away (429, too many requests) no test runs. So a step starts it: from Docker
Hub, or else from Docker's own copy of its official images on Amazon, the same image. Each is
tried again after a wait before the job gives up. Standard library only: it runs before the pins
are in. On your own machine the database is compose.yaml's.
"""

from __future__ import annotations

import subprocess
import sys
import time

IMAGES = ("postgres:16", "public.ecr.aws/docker/library/postgres:16")
ROUNDS = 4
#: Before the second round, in seconds; twice as long before each one after.
PAUSE = 15
NAME = "site-postgres"
#: How many seconds the database has to answer.
ANSWERS = 60


def _docker(*words: str, quiet: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603  (docker, with our own words)
        ["docker", *words],  # noqa: S607
        check=False,
        capture_output=quiet,
        text=True,
    )


def pulled() -> str | None:
    """The first of `IMAGES` a store gives, or None when none does."""
    for turn in range(ROUNDS):
        if turn:
            time.sleep(PAUSE * 2 ** (turn - 1))
        for image in IMAGES:
            if _docker("pull", "--quiet", image).returncode == 0:
                return image
    return None


def answers() -> bool:
    """Whether the database answers within `ANSWERS` seconds."""
    for second in range(ANSWERS):
        if second:
            time.sleep(1)
        state = _docker("inspect", "--format", "{{.State.Health.Status}}", NAME, quiet=True)
        if state.stdout.strip() == "healthy":
            return True
    return False


def main() -> int:
    image = pulled()
    if image is None:
        print(f"No store gave the Postgres image: {', '.join(IMAGES)}.", file=sys.stderr)
        return 1
    # The test role and its password are this throwaway database's alone. Over TCP, since the
    # image's own set-up answers on its socket before the database is ready.
    started = _docker(
        *("run", "--detach", "--name", NAME, "--publish", "5432:5432"),
        *("--env", "POSTGRES_USER=site", "--env", "POSTGRES_PASSWORD=site"),
        *("--env", "POSTGRES_DB=site"),
        *("--health-cmd", "pg_isready -h 127.0.0.1 -U site"),
        *("--health-interval", "2s", "--health-timeout", "3s", "--health-retries", "30"),
        image,
    )
    if started.returncode == 0 and answers():
        print(f"Postgres is up, from {image}.")
        return 0
    print(f"Postgres from {image} didn't answer.", file=sys.stderr)
    _docker("logs", NAME)
    return 1


if __name__ == "__main__":
    sys.exit(main())
