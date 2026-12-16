"""tools.ci_postgres, the database the workflows' jobs test against: it comes from the first
store that has it, and a store that refuses for a while costs a wait, not the job."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

from tools import ci_postgres

ROOT = Path(__file__).resolve().parent.parent
HUB, AMAZON = ci_postgres.IMAGES


class Docker:
    """Stands in for `docker`: which images it can pull, from which try, and the health it tells."""

    def __init__(self, *, pulls: dict[str, int], health: tuple[str, ...] = ("healthy",)) -> None:
        self.pulls = pulls
        self.health = list(health)
        self.asked: list[str] = []
        self.ran: list[list[str]] = []

    def __call__(self, command: list[str], **options: object) -> subprocess.CompletedProcess[str]:
        assert command[0] == "docker"
        self.ran.append(command)
        if command[1] == "pull":
            image = command[-1]
            self.asked.append(image)
            good = self.asked.count(image) >= self.pulls.get(image, 1_000)
            return subprocess.CompletedProcess(command, 0 if good else 1, "", "")
        if command[1] == "inspect":
            state = self.health.pop(0) if len(self.health) > 1 else self.health[0]
            return subprocess.CompletedProcess(command, 0, f"{state}\n", "")
        return subprocess.CompletedProcess(command, 0, "", "")

    def started(self) -> list[str]:
        """The image of each container run."""
        return [command[-1] for command in self.ran if command[1] == "run"]


@pytest.fixture
def waits(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """The waits asked for, none of them taken."""
    taken: list[float] = []
    monkeypatch.setattr(ci_postgres.time, "sleep", taken.append)
    return taken


def _with(monkeypatch: pytest.MonkeyPatch, docker: Docker) -> Docker:
    monkeypatch.setattr(ci_postgres.subprocess, "run", docker)
    return docker


def test_it_comes_from_docker_hub_with_no_wait(
    monkeypatch: pytest.MonkeyPatch, waits: list[float]
) -> None:
    docker = _with(monkeypatch, Docker(pulls={HUB: 1, AMAZON: 1}))
    assert ci_postgres.main() == 0
    assert docker.asked == [HUB]
    assert docker.started() == [HUB]
    assert waits == []


def test_docker_hub_refusing_it_comes_from_amazon(
    monkeypatch: pytest.MonkeyPatch, waits: list[float]
) -> None:
    """2026-12-16: 429 from Docker Hub for over half an hour, and no test ran."""
    docker = _with(monkeypatch, Docker(pulls={AMAZON: 1}))
    assert ci_postgres.main() == 0
    assert docker.started() == [AMAZON]
    assert waits == []


def test_both_refusing_each_is_tried_again_after_a_wait(
    monkeypatch: pytest.MonkeyPatch, waits: list[float]
) -> None:
    docker = _with(monkeypatch, Docker(pulls={HUB: 2}))
    assert ci_postgres.main() == 0
    assert docker.asked == [HUB, AMAZON, HUB]
    assert len(waits) == 1


def test_with_no_store_to_give_it_the_job_fails_and_says_so(
    monkeypatch: pytest.MonkeyPatch, waits: list[float], capsys: pytest.CaptureFixture[str]
) -> None:
    docker = _with(monkeypatch, Docker(pulls={}))
    assert ci_postgres.main() == 1
    assert docker.started() == []
    assert docker.asked == [HUB, AMAZON] * ci_postgres.ROUNDS
    assert "No store gave" in capsys.readouterr().err


def test_it_waits_till_the_database_answers(
    monkeypatch: pytest.MonkeyPatch, waits: list[float]
) -> None:
    _with(monkeypatch, Docker(pulls={HUB: 1}, health=("starting", "starting", "healthy")))
    assert ci_postgres.main() == 0
    assert len(waits) == 2


def test_a_database_that_never_answers_fails_the_job_with_its_log(
    monkeypatch: pytest.MonkeyPatch, waits: list[float], capsys: pytest.CaptureFixture[str]
) -> None:
    docker = _with(monkeypatch, Docker(pulls={HUB: 1}, health=("starting",)))
    assert ci_postgres.main() == 1
    assert docker.ran[-1][:2] == ["docker", "logs"]
    assert "didn't answer" in capsys.readouterr().err


@pytest.mark.parametrize(("name", "jobs"), [("ci.yml", 1), ("e2e.yml", 2)])
def test_every_job_with_a_database_starts_it_this_way(name: str, jobs: int) -> None:
    """A job's `services:` come from Docker Hub alone, before any step can do better."""
    workflow = (ROOT / ".github" / "workflows" / name).read_text("utf-8")
    assert not re.search(r"^\s*services:", workflow, re.MULTILINE)
    assert workflow.count("run: python -m tools.ci_postgres") == jobs
    assert workflow.count("TEST_DATABASE_URL: postgresql://") == jobs
