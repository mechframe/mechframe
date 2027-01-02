"""tools.pip_audit: pip-audit with an allowlist that can't outlive its reasons."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

from tools import pip_audit

TODAY = date(2026, 12, 22)
GHSA = "GHSA-rr9w-vmjp-9cg9"
CVE = "CVE-2026-137940"


def _vuln(ident: str = CVE, *aliases: str, fixed: tuple[str, ...] = ()) -> dict[str, Any]:
    return {"id": ident, "aliases": list(aliases), "fix_versions": list(fixed), "description": "x"}


def _report(package: str = "pillow", *vulns: dict[str, Any]) -> dict[str, Any]:
    """What `pip-audit -f json` prints: every package, and what each is hit by."""
    return {
        "dependencies": [
            {"name": "fastapi", "version": "0.160.0", "vulns": []},
            {"name": package, "version": "13.0.0", "vulns": list(vulns)},
        ],
        "fixes": [],
    }


def _entry(**changes: Any) -> dict[str, Any]:
    entry = {
        "id": GHSA,
        "package": "pillow",
        "until": "2027-01-15",
        "why": "No fix yet.",
        "latest": "13.0.0",
        "unused": ["ImageMath"],
    }
    return {name: value for name, value in (entry | changes).items() if value is not None}


def _check(report: dict[str, Any], *entries: dict[str, Any], **given: Any) -> list[str]:
    given = {"today": TODAY, "newest": {"pillow": "13.0.0"}, "used": lambda name: []} | given
    return pip_audit.check(report, list(entries), **given)


HIT = _report("pillow", _vuln(CVE, GHSA))


def test_an_allowed_advisory_passes_by_its_id_or_any_alias() -> None:
    assert _check(HIT, _entry()) == []
    # PyPI may name it by its own id later, and the GHSA one only as an alias.
    assert _check(_report("pillow", _vuln("PYSEC-2026-1", CVE, GHSA)), _entry()) == []
    assert _check(_report("pillow", _vuln(GHSA)), _entry()) == []


def test_nothing_reported_and_nothing_allowed_passes() -> None:
    assert _check(_report()) == []


def test_any_other_advisory_fails_even_in_the_same_package() -> None:
    other = _vuln("CVE-2027-1", "GHSA-aaaa-bbbb-cccc", fixed=("13.1.0",))
    assert _check(_report("pillow", _vuln(CVE, GHSA), other), _entry()) == [
        "CVE-2027-1 (pillow 13.0.0) isn't allowed: upgrade to 13.1.0."
    ]
    assert _check(_report("pillow", _vuln("CVE-2027-2"))) == [
        "CVE-2027-2 (pillow 13.0.0) isn't allowed, and no release fixes it: SPEC 16 says "
        "when it may go in pip_audit_allow.json."
    ]


def test_an_allowance_covers_its_own_package_only() -> None:
    problems = _check(_report("pillow-simd", _vuln(CVE, GHSA)), _entry())
    assert any(p.startswith(f"{CVE} (pillow-simd 13.0.0) isn't allowed") for p in problems)


def test_an_allowance_ends() -> None:
    assert _check(HIT, _entry(until="2026-12-21")) == [
        f"{GHSA}'s allowance ended on 2026-12-21: upgrade, or renew it on purpose."
    ]
    assert _check(HIT, _entry(until="2026-12-22")) == []


def test_an_allowance_is_ninety_days_at_most() -> None:
    last = TODAY + timedelta(days=90)
    assert _check(HIT, _entry(until=last.isoformat())) == []
    assert _check(HIT, _entry(until=(last + timedelta(days=1)).isoformat())) == [
        f"{GHSA}'s allowance runs past {last}: 90 days at most."
    ]


def test_an_allowance_no_longer_needed_fails() -> None:
    assert _check(_report(), _entry()) == [
        f"{GHSA} is allowed but pip-audit no longer reports it in pillow: remove it from "
        "pip_audit_allow.json."
    ]


def test_an_allowance_ends_when_a_release_fixes_it() -> None:
    fixed = _report("pillow", _vuln(CVE, GHSA, fixed=("13.1.0",)))
    assert _check(fixed, _entry()) == [
        f"{GHSA} is fixed in pillow 13.1.0: upgrade, and remove it from pip_audit_allow.json."
    ]


def test_a_newer_release_of_the_package_fails_until_someone_looks() -> None:
    # The advisory may not name its fix the day it ships.
    assert _check(HIT, _entry(), newest={"pillow": "13.1.0"}) == [
        f"pillow 13.1.0 is out since {GHSA} was allowed at 13.0.0: if it fixes the advisory, "
        "upgrade and remove the entry; if not, set `latest` to 13.1.0."
    ]


def test_an_allowance_ends_when_our_code_names_the_part_with_the_flaw() -> None:
    asked = []

    def used(name: str) -> list[str]:
        asked.append(name)
        return ["modules/media/backend/media/pictures.py"]

    assert _check(HIT, _entry(), used=used) == [
        f"{GHSA} is allowed because nothing here uses ImageMath, but "
        "modules/media/backend/media/pictures.py names it."
    ]
    assert asked == ["ImageMath"]


@pytest.mark.parametrize(
    "missing",
    [
        {"id": None},
        {"package": None},
        {"why": " "},
        {"until": None},
        {"until": "soon"},
        {"latest": None},
        {"unused": None},
        {"unused": []},
        {"unused": "ImageMath"},
        {"unused": [" "]},
    ],
)
def test_an_entry_that_lacks_something_allows_nothing(missing: dict[str, Any]) -> None:
    problems = _check(HIT, _entry(**missing))
    assert "needs" in problems[0]
    assert any("isn't allowed" in problem for problem in problems)


@pytest.mark.parametrize(
    "report",
    [
        {},
        [],
        {"dependencies": []},
        {"dependencies": {}},
        {"dependencies": [{"name": "pillow"}]},
        {"dependencies": [{"name": "pillow", "skip_reason": "not on PyPI"}]},
    ],
)
def test_a_report_that_checked_nothing_is_an_error(report: Any) -> None:
    with pytest.raises(ValueError, match="didn't"):
        pip_audit.check(report, [], today=TODAY, newest={}, used=lambda name: [])


def test_it_finds_a_name_in_the_code_a_site_runs(tmp_path: Path) -> None:
    for path, text in {
        "modules/media/backend/media/a.py": "from PIL import ImageMath\n",
        "kernel/backend/kernel/b.py": 'import_module("PIL.ImageMath")\n',
        "harness/c.py": "from PIL import ImageMathematics, Image\n",
        "tests/test_d.py": "ImageMath\n",
        "modules/media/web/node_modules/e.py": "ImageMath\n",
        "kernel/readme.md": "ImageMath\n",
    }.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, "utf-8")
    assert pip_audit.used("ImageMath", root=tmp_path) == [
        "kernel/backend/kernel/b.py",
        "modules/media/backend/media/a.py",
    ]


def test_a_site_is_held_to_the_same_rules_over_its_own_code(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    site = tmp_path / "site"
    own = site / "backend" / "app" / "site" / "pictures.py"
    own.parent.mkdir(parents=True)
    own.write_text("from PIL import Image\n", "utf-8")
    ran = _Ran(json.dumps(HIT), 1)
    code, _ = _main(monkeypatch, tmp_path, ran, _entry(), argv=("--site", str(site)))
    assert (code, ran.cwd) == (0, site)
    assert "2027-01-15" in capsys.readouterr().out

    # Anything MechFrame doesn't list still fails, and so does a listed one past its date.
    assert _main(monkeypatch, tmp_path, ran, argv=("--site", str(site)))[0] == 1
    over = _entry(until="2026-12-01")
    assert _main(monkeypatch, tmp_path, ran, over, argv=("--site", str(site)))[0] == 1
    capsys.readouterr()

    own.write_text("from PIL import ImageMath\n", "utf-8")
    assert _main(monkeypatch, tmp_path, ran, _entry(), argv=("--site", str(site)))[0] == 1
    assert "backend/app/site/pictures.py names it" in capsys.readouterr().err


def test_a_site_whose_pins_lack_a_listed_advisory_passes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    clean = _Ran(json.dumps(_report()), 0)
    assert _main(monkeypatch, tmp_path, clean, _entry(), argv=("--site", str(tmp_path)))[0] == 0
    assert _main(monkeypatch, tmp_path, clean, _entry())[0] == 1  # MechFrame's own list is tidied


def _listed() -> list[dict[str, Any]]:
    listed: list[dict[str, Any]] = json.loads(pip_audit.ALLOW.read_text("utf-8"))["allow"]
    return listed


def test_the_projects_list_is_well_formed() -> None:
    for entry in _listed():
        assert set(entry) == {"id", "package", "until", "why", "latest", "unused"}
        assert entry["id"].startswith("GHSA-")
        date.fromisoformat(entry["until"])


def test_our_code_uses_nothing_an_allowance_says_it_doesnt() -> None:
    # The audit runs last in CI. This fails with the tests, and in a local run.
    for entry in _listed():
        for name in entry["unused"]:
            assert pip_audit.used(name) == [], f"{entry['id']} is allowed while {name} is unused"


def test_the_search_reads_the_real_code() -> None:
    # The positive control: a name the code does use is found.
    assert "modules/media/backend/media/pictures.py" in pip_audit.used("ImageOps")


class _Ran:
    def __init__(self, stdout: str, returncode: int, stderr: str = "") -> None:
        self.stdout, self.returncode, self.stderr = stdout, returncode, stderr
        self.cwd: Path | None = None


def _main(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    ran: _Ran,
    *entries: dict[str, Any],
    newest: str = "13.0.0",
    argv: tuple[str, ...] = (),
) -> tuple[int, list[list[str]]]:
    commands: list[list[str]] = []

    def run(command: list[str], **kwargs: Any) -> _Ran:
        commands.append(command)
        ran.cwd = kwargs["cwd"]
        return ran

    allow = tmp_path / "pip_audit_allow.json"
    allow.write_text(json.dumps({"allow": list(entries)}), "utf-8")
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(pip_audit, "ALLOW", allow)
    monkeypatch.setattr(pip_audit, "_newest", lambda package: newest)
    return pip_audit.main(argv, today=TODAY), commands


def test_main_audits_every_file_and_says_what_it_allowed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, commands = _main(monkeypatch, tmp_path, _Ran(json.dumps(HIT), 1), _entry())
    assert code == 0
    assert commands == [
        [
            *(sys.executable, "-m", "pip_audit", "--strict", "--progress-spinner", "off"),
            *("--require-hashes", "--disable-pip", "--format", "json"),
            *("-r", "requirements.txt", "-r", "requirements-dev.txt"),
            *("-r", "requirements-mcp.txt"),
        ]
    ]
    out = capsys.readouterr().out
    assert GHSA in out
    assert "2027-01-15" in out

    code, _ = _main(monkeypatch, tmp_path, _Ran(json.dumps(_report()), 0))
    assert code == 0
    assert "no known vulnerabilities" in capsys.readouterr().out


def test_main_fails_on_an_advisory_and_on_a_newer_release(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _main(monkeypatch, tmp_path, _Ran(json.dumps(HIT), 1))[0] == 1
    assert f"{CVE} (pillow 13.0.0) isn't allowed" in capsys.readouterr().err
    code, _ = _main(monkeypatch, tmp_path, _Ran(json.dumps(HIT), 1), _entry(), newest="13.1.0")
    assert code == 1
    assert "pillow 13.1.0 is out" in capsys.readouterr().err


@pytest.mark.parametrize(
    "ran",
    [
        _Ran("", 1, "a dependency couldn't be collected"),
        _Ran("not json", 0),
        _Ran(json.dumps(_report()), 1),
        _Ran(json.dumps(HIT), 2),
    ],
)
def test_main_fails_when_pip_audit_didnt_finish(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, ran: _Ran, capsys: pytest.CaptureFixture[str]
) -> None:
    # An audit that broke must never read as one that found nothing.
    assert _main(monkeypatch, tmp_path, ran, _entry())[0] == 2
    assert "Couldn't check" in capsys.readouterr().err


def test_main_fails_when_pypi_doesnt_say_the_newest_release(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def refuse(package: str) -> str:
        raise OSError("no route")

    allow = tmp_path / "pip_audit_allow.json"
    allow.write_text(json.dumps({"allow": [_entry()]}), "utf-8")
    monkeypatch.setattr(pip_audit, "ALLOW", allow)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: _Ran(json.dumps(HIT), 1))
    monkeypatch.setattr(pip_audit, "_newest", refuse)
    assert pip_audit.main(today=TODAY) == 2
    assert "no route" in capsys.readouterr().err


def test_ci_runs_it_and_ignores_nothing_by_hand() -> None:
    workflow = (pip_audit.ROOT / ".github" / "workflows" / "ci.yml").read_text("utf-8")
    assert re.search(r"^\s*run: python -m tools\.pip_audit$", workflow, re.MULTILINE)
    assert "--ignore-vuln" not in workflow
