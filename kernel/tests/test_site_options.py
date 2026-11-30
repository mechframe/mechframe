"""The site's options (hook 12, decision 0082; `dev plans/contracts/video-and-players.md`
§2 C): a module that takes options gives `SITE_OPTIONS`, the type it takes, in
its `__init__.py`; the site hands `create_app` and the worker one mapping, by
module id; the start refuses what it can't take, and `kernel.site_options`
answers a module's value, or None."""

from __future__ import annotations

import sys
import textwrap
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

import kernel
from kernel import site_options
from kernel.app import assemble, create_app
from kernel.modules import InstalledModule, Manifest, load_module
from kernel.worker import create_worker

from .conftest import make_config


@dataclass(frozen=True)
class Lineup:
    """A module's own options type, as featured's `Players` is."""

    names: tuple[str, ...]


def _module(module_id: str, takes: object = None) -> InstalledModule:
    manifest = Manifest.from_dict({"id": module_id, "name": module_id.title(), "version": "0.1.0"})
    return InstalledModule(manifest, site_options=takes)  # type: ignore[arg-type]


@pytest.fixture(autouse=True)
def _none_given() -> Iterator[None]:
    """Each test starts, and leaves, with no options installed."""
    assemble(modules=(), config=make_config())
    yield
    assemble(modules=(), config=make_config())


def test_a_module_gets_its_own_value_and_the_rest_none() -> None:
    lineup = Lineup(("spotlight",))
    assemble(
        modules=[_module("players", Lineup), _module("blog")],
        config=make_config(),
        options={"players": lineup},
    )
    assert site_options("players") is lineup
    assert site_options("blog") is None
    assert site_options("nowhere") is None
    assert kernel.site_options is site_options


def test_no_options_given_answers_none_for_a_module_that_takes_them() -> None:
    assemble(modules=[_module("players", Lineup)], config=make_config())
    assert site_options("players") is None


def test_each_start_replaces_what_the_last_one_installed() -> None:
    assemble(
        modules=[_module("players", Lineup)],
        config=make_config(),
        options={"players": Lineup(("spotlight",))},
    )
    assemble(modules=[_module("players", Lineup)], config=make_config(), options={})
    assert site_options("players") is None


def test_the_start_refuses_an_id_that_isnt_installed() -> None:
    with pytest.raises(RuntimeError, match=r"Refusing to start: OPTIONS names playrs, which isn't"):
        assemble(
            modules=[_module("players", Lineup)],
            config=make_config(),
            options={"playrs": Lineup(())},
        )


def test_the_start_refuses_a_module_that_takes_no_options() -> None:
    with pytest.raises(RuntimeError, match=r"OPTIONS names blog, which takes no options"):
        assemble(modules=[_module("blog")], config=make_config(), options={"blog": Lineup(())})


@pytest.mark.parametrize("given", [{"names": ["spotlight"]}, ("spotlight",), None, "spotlight"])
def test_the_start_refuses_a_value_that_isnt_the_modules_type(given: object) -> None:
    with pytest.raises(RuntimeError, match=r"OPTIONS gives players .*; it takes a Lineup"):
        assemble(
            modules=[_module("players", Lineup)],
            config=make_config(),
            options={"players": given},
        )


@pytest.mark.parametrize("takes", [Lineup(()), "Lineup", 42])
def test_the_start_refuses_site_options_that_isnt_a_type(takes: object) -> None:
    with pytest.raises(RuntimeError, match=r"players's SITE_OPTIONS isn't a type"):
        assemble(modules=[_module("players", takes)], config=make_config())


def test_the_start_refuses_options_keyed_by_anything_but_an_id() -> None:
    with pytest.raises(RuntimeError, match=r"OPTIONS is keyed by module id"):
        assemble(
            modules=[_module("players", Lineup)],
            config=make_config(),
            options={1: Lineup(())},  # type: ignore[dict-item]
        )


def test_create_app_hands_its_options_to_the_start() -> None:
    lineup = Lineup(("spotlight",))
    create_app(
        modules=[_module("players", Lineup)], config=make_config(), options={"players": lineup}
    )
    assert site_options("players") is lineup
    with pytest.raises(RuntimeError, match=r"OPTIONS names blog"):
        create_app(modules=[], config=make_config(), options={"blog": lineup})


def test_a_worker_of_its_own_hands_its_options_to_the_start() -> None:
    lineup = Lineup(("spotlight",))
    create_worker(
        modules=[_module("players", Lineup)], config=make_config(), options={"players": lineup}
    )
    assert site_options("players") is lineup
    with pytest.raises(RuntimeError, match=r"OPTIONS names blog"):
        create_worker(modules=[], config=make_config(), options={"blog": lineup})


def test_load_module_finds_site_options_in_init(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Discovery itself: a test that builds InstalledModule by hand passes without it.
    package = tmp_path / "lineups"
    package.mkdir()
    (package / "__init__.py").write_text(textwrap.dedent("""
            from dataclasses import dataclass

            @dataclass(frozen=True)
            class Lineup:
                names: tuple[str, ...]

            SITE_OPTIONS = Lineup
            """))
    manifest = tmp_path / "module.json"
    manifest.write_text('{"id": "lineups", "name": "Lineups", "version": "0.1.0"}')
    (tmp_path / "plain").mkdir()
    (tmp_path / "plain" / "__init__.py").write_text("")
    plain = tmp_path / "plain.json"
    plain.write_text('{"id": "plain", "name": "Plain", "version": "0.1.0"}')
    monkeypatch.syspath_prepend(str(tmp_path))
    try:
        found = load_module(manifest)
        taken = found.site_options
        assert isinstance(taken, type)
        assert taken.__name__ == "Lineup"
        assert load_module(plain).site_options is None
        value = taken(("spotlight",))
        assemble(modules=[found], config=make_config(), options={"lineups": value})
        assert site_options("lineups") is value
    finally:
        for name in [each for each in sys.modules if each.startswith(("lineups", "plain"))]:
            del sys.modules[name]
