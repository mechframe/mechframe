"""`--dry-run` and `--json` on `new`, `add` and `remove` (decision 0145): the plan is what the run
then does, and making it writes nothing. `upgrade` had both (decisions 0053 and 0130)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from mechframe import lock
from mechframe.__main__ import main

from .conftest import tree


def _json(capsys: pytest.CaptureFixture[str], *argv: str, exits: int = 0) -> dict[str, Any]:
    capsys.readouterr()
    assert main([*argv, "--json"]) == exits
    data: dict[str, Any] = json.loads(capsys.readouterr().out)
    return data


def test_new_says_what_it_would_make_then_makes_it(
    site_maker: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "shop"
    asked = ["new", str(folder), "--recipe", "fixture-notebook", "--root", str(site_maker)]
    planned = _json(capsys, *asked, "--dry-run")
    assert not folder.exists()
    assert planned["wrote"] is False
    assert [each["id"] for each in planned["added"]] == ["fixture-notes", "fixture-pins"]
    assert planned["recipe"] == "fixture-notebook"
    assert planned["recipe_settings"]
    made = _json(capsys, *asked)
    assert (folder / lock.NAME).is_file()
    assert {**planned, "wrote": True} == made


@pytest.mark.parametrize(
    ("change", "why"),
    [
        ({"requires": {"kernel": "^0.1", "modules": {"fixture-notes": "^0.2"}}}, "^0.2"),
        ({"requires": {"kernel": "^9.0", "modules": {"fixture-notes": "^0.1"}}}, "the kernel"),
        ({"env": "fixture-notes"}, "sets already"),
    ],
)
def test_a_recipe_that_cant_be_made_has_no_plan_either(
    site_maker: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    change: dict[str, Any],
    why: str,
) -> None:
    """(PR 351's review.)"""
    modules = site_maker / "modules"
    path = modules / "fixture-pins" / "module.json"
    manifest = json.loads(path.read_text("utf-8")) | change
    if manifest["env"] == "fixture-notes":
        manifest["env"] = json.loads(
            (modules / "fixture-notes" / "module.json").read_text("utf-8")
        )["env"]
    path.write_text(json.dumps(manifest), "utf-8")
    folder = tmp_path / "shop"
    asked = ["new", str(folder), "--recipe", "fixture-notebook", "--root", str(site_maker)]
    planned = _json(capsys, *asked, "--dry-run", exits=2)
    assert why in planned["refused"]
    assert _json(capsys, *asked, exits=2) == planned
    assert not folder.exists()


def test_add_says_what_it_would_bring_then_brings_it(
    site_maker: Path, made: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = tree(made)
    asked = ["add", "fixture-pins", "--site", str(made), "--root", str(site_maker)]
    planned = _json(capsys, *asked, "--dry-run")
    assert tree(made) == before
    assert planned["wrote"] is False
    assert [each["id"] for each in planned["added"]] == ["fixture-notes", "fixture-pins"]
    assert planned["added"][0]["settings"][0]["name"] == "FIXTURE_NOTES_FEED_URL"
    assert planned["added"][0]["migrations"] is True
    done = _json(capsys, *asked)
    assert tree(made) != before
    assert {**planned, "wrote": True} == done


def test_remove_says_what_would_go_then_takes_it(
    site_maker: Path, made: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = ["--site", str(made), "--root", str(site_maker)]
    assert main(["add", "fixture-notes", *root]) == 0
    router = made / "backend/modules/fixture_notes/router.py"
    router.write_text("router = 1\n", "utf-8")
    before = tree(made)
    planned = _json(capsys, "remove", "fixture-notes", *root, "--dry-run")
    assert tree(made) == before
    assert planned["edited"] == ["backend/modules/fixture_notes/router.py"]
    assert planned["keeps_migrations"] is True
    done = _json(capsys, "remove", "fixture-notes", *root)
    assert not router.exists()
    assert {**planned, "wrote": True} == done


def test_without_json_a_plan_says_nothing_was_written(
    site_maker: Path, made: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = ["--root", str(site_maker)]
    assert main(["new", str(tmp_path / "x"), *root, "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "Would make x in" in out
    assert out.endswith("Nothing was written.\n")
    assert "Next, in" not in out
    site = ["--site", str(made), *root]
    assert main(["add", "fixture-notes", *site, "--dry-run"]) == 0
    assert "Would add fixture-notes 0.1.0 to" in capsys.readouterr().out
    assert main(["add", "fixture-notes", *site]) == 0
    capsys.readouterr()
    assert main(["remove", "fixture-notes", *site, "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "Would remove fixture-notes from" in out
    assert out.endswith("Nothing was written.\n")


def test_a_refusal_in_json_says_why(
    site_maker: Path, made: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = ["--root", str(site_maker)]
    site = ["--site", str(made), *root]
    for argv, why in (
        (["new", str(tmp_path / "y"), "--recipe", "nope", *root], "There's no recipe nope"),
        (["add", "nope", *site], "has no module nope"),
        (["remove", "nope", *site], "nope isn't in the site"),
    ):
        assert why in _json(capsys, *argv, exits=2)["refused"]
