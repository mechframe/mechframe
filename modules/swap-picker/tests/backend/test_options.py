"""What a site's code gives swap-picker (`swap_picker.options`, hook 12): each value is
checked as the site's process starts, with a sentence that names it."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from swap_picker import options
from swap_picker.options import Color, Options, Place, Render

from kernel import load_module


def _render(**fields: Any) -> Render:
    given: dict[str, Any] = {
        "key": "tart",
        "label": "Tart",
        "src": "/renders/tart.webp",
        "width": 1200,
        "height": 900,
    }
    return Render(**{**given, **fields})


def test_the_module_takes_its_own_options() -> None:
    module = load_module(Path(__file__).resolve().parents[2] / "module.json")
    assert module.site_options is Options


def test_a_sites_values_are_found_by_key_and_kept_in_order() -> None:
    found = Options(
        renders=tuple(_render(key=f"loaf-{number}") for number in range(60)),
        colors=(Color("mint", "Mint", "#BFE8D0"),),
        places=(Place("base", "the home page, under Pick your base"),),
    )
    assert len(found.renders) == 60  # no limit on how many a site draws
    assert found.render("loaf-7") is found.renders[7]
    assert found.render("gone") is found.render(None) is None
    mint = found.color("mint")
    assert mint is not None
    assert mint.swatch == "#bfe8d0"
    assert found.color("plum") is None
    assert found.place("base") is found.places[0]
    assert found.place("side") is None


def test_a_site_that_gives_none_has_none(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(options, "site_options", lambda module_id: None)
    assert options.given() == Options()


@pytest.mark.parametrize(
    ("fields", "said"),
    [
        ({"key": "Tart 1"}, "A render's key"),
        ({"label": ""}, "label"),
        ({"src": "https://elsewhere.test/tart.webp"}, "a file on the site"),
        ({"src": "//elsewhere.test/tart.webp"}, "a file on the site"),
        ({"src": "/renders/../secret"}, "a file on the site"),
        ({"src": "/"}, "a file on the site"),
        ({"blink": "/renders/"}, "a file on the site"),
        ({"blink": "tart-blink.webp"}, "a file on the site"),
        ({"width": 0}, "whole pixels"),
        ({"height": 1.5}, "whole pixels"),
        ({"width": True}, "whole pixels"),
        ({"alt": "x" * 2000}, "alt"),
    ],
)
def test_a_render_that_cant_be_one_is_refused(fields: dict[str, Any], said: str) -> None:
    with pytest.raises(ValueError, match=said):
        _render(**fields)


def test_a_colour_a_place_and_a_key_given_twice_are_refused() -> None:
    with pytest.raises(ValueError, match="#rrggbb"):
        Color("mint", "Mint", "mint")
    with pytest.raises(ValueError, match="A place's key"):
        Place("Wide!", "Wide")
    with pytest.raises(ValueError, match="where"):
        Place("base", " ")
    with pytest.raises(ValueError, match="twice"):
        Options(renders=(_render(), _render(label="Again")))
    with pytest.raises(ValueError, match="Color values"):
        Options(colors=(Place("base", "the home page"),))  # type: ignore[arg-type]
