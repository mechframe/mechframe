"""tools.ci_postgres, the database the workflows' jobs test against, and the site template's own
(`backend/tests/ci_postgres.py`): it comes from the first store that has it, and a store that
refuses for a while costs a wait, not the job."""

from __future__ import annotations

import importlib.util
import re
import subprocess
from pathlib import Path
from types import ModuleType

import pytest

from tools import ci_postgres

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "templates" / "site"
#: How the template's CI starts its database; its smoke test in e2e.yml starts it the same way.
IN_A_SITE = "python backend/tests/ci_postgres.py"
HUB, AMAZON = ci_postgres.IMAGES


def _the_sites() -> ModuleType:
    """The template's script, by its path: a site's `backend/tests` is no package."""
    path = SITE / "backend" / "tests" / "ci_postgres.py"
    spec = importlib.util.spec_from_file_location("site_ci_postgres", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(params=["mechframe", "site"])
def starter(request: pytest.FixtureRequest) -> ModuleType:
    """MechFrame's, and a site's."""
    return ci_postgres if request.param == "mechframe" else _the_sites()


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
def waits(monkeypatch: pytest.MonkeyPatch, starter: ModuleType) -> list[float]:
    """The waits asked for, none of them taken."""
    taken: list[float] = []
    monkeypatch.setattr(starter.time, "sleep", taken.append)
    return taken


def _with(monkeypatch: pytest.MonkeyPatch, starter: ModuleType, docker: Docker) -> Docker:
    monkeypatch.setattr(starter.subprocess, "run", docker)
    return docker


def test_it_comes_from_docker_hub_with_no_wait(
    monkeypatch: pytest.MonkeyPatch, starter: ModuleType, waits: list[float]
) -> None:
    docker = _with(monkeypatch, starter, Docker(pulls={HUB: 1, AMAZON: 1}))
    assert starter.main() == 0
    assert docker.asked == [HUB]
    assert docker.started() == [HUB]
    assert waits == []


def test_docker_hub_refusing_it_comes_from_amazon(
    monkeypatch: pytest.MonkeyPatch, starter: ModuleType, waits: list[float]
) -> None:
    """2026-12-16: 429 from Docker Hub for over half an hour, and no test ran."""
    docker = _with(monkeypatch, starter, Docker(pulls={AMAZON: 1}))
    assert starter.main() == 0
    assert docker.started() == [AMAZON]
    assert waits == []


def test_both_refusing_each_is_tried_again_after_a_wait(
    monkeypatch: pytest.MonkeyPatch, starter: ModuleType, waits: list[float]
) -> None:
    docker = _with(monkeypatch, starter, Docker(pulls={HUB: 2}))
    assert starter.main() == 0
    assert docker.asked == [HUB, AMAZON, HUB]
    assert len(waits) == 1


def test_with_no_store_to_give_it_the_job_fails_and_says_so(
    monkeypatch: pytest.MonkeyPatch,
    starter: ModuleType,
    waits: list[float],
    capsys: pytest.CaptureFixture[str],
) -> None:
    docker = _with(monkeypatch, starter, Docker(pulls={}))
    assert starter.main() == 1
    assert docker.started() == []
    assert docker.asked == [HUB, AMAZON] * starter.ROUNDS
    assert "No store gave" in capsys.readouterr().err


def test_it_waits_till_the_database_answers(
    monkeypatch: pytest.MonkeyPatch, starter: ModuleType, waits: list[float]
) -> None:
    _with(monkeypatch, starter, Docker(pulls={HUB: 1}, health=("starting", "starting", "healthy")))
    assert starter.main() == 0
    assert len(waits) == 2


def test_a_database_that_never_answers_fails_the_job_with_its_log(
    monkeypatch: pytest.MonkeyPatch,
    starter: ModuleType,
    waits: list[float],
    capsys: pytest.CaptureFixture[str],
) -> None:
    docker = _with(monkeypatch, starter, Docker(pulls={HUB: 1}, health=("starting",)))
    assert starter.main() == 1
    assert docker.ran[-1][:2] == ["docker", "logs"]
    assert "didn't answer" in capsys.readouterr().err


def test_the_database_takes_the_role_the_jobs_connect_with(
    monkeypatch: pytest.MonkeyPatch, starter: ModuleType, waits: list[float]
) -> None:
    docker = _with(monkeypatch, starter, Docker(pulls={HUB: 1}))
    assert starter.main() == 0
    (run,) = [command for command in docker.ran if command[1] == "run"]
    ours = starter is ci_postgres
    role = "mechframe" if ours else "site"
    for setting in ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB"):
        assert f"{setting}={role}" in run
    assert f"pg_isready -h 127.0.0.1 -U {role}" in run
    workflow = (ROOT if ours else SITE) / ".github" / "workflows" / "ci.yml"
    assert f"postgresql://{role}:{role}@localhost:5432/postgres" in workflow.read_text("utf-8")


@pytest.mark.parametrize(
    ("path", "command", "jobs"),
    [
        (".github/workflows/ci.yml", "python -m tools.ci_postgres", 1),
        (".github/workflows/e2e.yml", "python -m tools.ci_postgres", 1),
        # The job that makes a site starts the database as the site's own CI does.
        (".github/workflows/e2e.yml", f"python templates/site/{IN_A_SITE.split()[1]}", 1),
        ("templates/site/.github/workflows/ci.yml", IN_A_SITE, 2),
    ],
)
def test_every_job_with_a_database_starts_it_this_way(path: str, command: str, jobs: int) -> None:
    """A job's `services:` come from Docker Hub alone, before any step can do better."""
    workflow = (ROOT / path).read_text("utf-8")
    assert not re.search(r"^\s*services:", workflow, re.MULTILINE)
    assert workflow.count(f"run: {command}\n") == jobs
    starts = re.findall(r"^\s*run: python .*ci_postgres(?:\.py)?$", workflow, re.MULTILINE)
    assert workflow.count("TEST_DATABASE_URL: postgresql://") == len(starts)


def test_the_tests_have_the_client_tools_of_that_databases_version() -> None:
    """backups runs `pg_dump` of the database's own version, and GitHub's machine has whichever
    came with it: 18's on 2026-12-30, with the tests' database at 16."""
    (major,) = {image.rpartition(":")[2] for image in ci_postgres.IMAGES}
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text("utf-8")
    assert f"--no-install-recommends postgresql-client-{major}\n" in workflow
    assert f"/usr/lib/postgresql/{major}/bin/pg_dump --version\n" in workflow
    assert workflow.index("postgresql-client-") < workflow.index("python -m pytest --cov")
