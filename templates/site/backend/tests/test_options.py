"""The site names its modules' options in `app/site/options.py` (MechFrame's
hook 12, decision 0082), and every process it starts takes them: the web app,
a worker of its own, the seed and the owner's link. Each is shown a name no
module here has, and each refuses to start on it, so each read the file. They
hold whatever the site names there: a new site's own are empty, which MechFrame's
template tests check (Codex and CodeRabbit on #183)."""

from __future__ import annotations

import importlib
import sys
from collections.abc import Iterator
from types import ModuleType

import pytest

import app.site.options as site_options

#: An id no module of a site has: the kernel refuses to start on it.
STRANGER = {"no-such-module": object()}
REFUSED = "OPTIONS names no-such-module, which isn't installed"


@pytest.fixture
def stranger(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(site_options, "OPTIONS", STRANGER)
    yield
    monkeypatch.undo()
    # Each process's module again as it is, with the site's own OPTIONS.
    for name in ("app.worker", "app.seed", "app.owner"):
        if name in sys.modules:
            importlib.reload(sys.modules[name])
    sys.modules.pop("app.main", None)


def _fresh(name: str) -> ModuleType:
    if name in sys.modules:
        return importlib.reload(sys.modules[name])
    return importlib.import_module(name)


@pytest.mark.usefixtures("stranger")
def test_the_web_app_starts_with_the_sites_options() -> None:
    sys.modules.pop("app.main", None)
    with pytest.raises(RuntimeError, match=REFUSED):
        importlib.import_module("app.main")


@pytest.mark.usefixtures("stranger")
def test_a_worker_of_its_own_starts_with_the_sites_options(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    worker = _fresh("app.worker")
    # A worker that did start returns here rather than run until stopped.
    monkeypatch.setattr(worker, "serve", lambda _worker: 0)
    with pytest.raises(RuntimeError, match=REFUSED):
        worker.main()


@pytest.mark.usefixtures("stranger")
def test_the_seed_starts_with_the_sites_options(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("MECHFRAME_ALLOW_SEED", "1")
    seed = _fresh("app.seed")
    assert seed.main([]) == 2
    assert REFUSED in capsys.readouterr().err


@pytest.mark.usefixtures("stranger")
def test_the_owners_link_starts_with_the_sites_options() -> None:
    owner = _fresh("app.owner")
    with pytest.raises(RuntimeError, match=REFUSED):
        owner.main(["owner@site.test"])
