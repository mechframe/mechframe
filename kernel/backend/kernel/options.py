"""The site's options for its modules (hook 12, decision 0082; SPEC.md sections 6 and 7).

Some choices are the site's code's, not its owner's: which players featured
holds and where each shows, say. They're made in the site's
`backend/app/site/options.py`, `OPTIONS`, one mapping by module id, and handed
to `create_app(options=OPTIONS)` and to every other process the site starts
(`create_worker`, the seed, the owner's link), so each reads the same.

- **A module that takes options** gives the type it takes as `SITE_OPTIONS` in
  its `__init__.py` (`load_module` finds it), and reads its value with
  `kernel.site_options(module_id)`: the value, or None when the site names none.
  The type checks its own value as it's made (featured's `Players` refuses a
  repeated key), so a site with a bad one fails at its import.
- **The start refuses** what it can't take: an id that isn't installed, a
  module that takes no options, a value that isn't the module's type, and a
  `SITE_OPTIONS` that isn't a type.
- **A module that takes none** declares nothing and loses nothing. Its
  settings stay the owner's (kernel.settings): an option is for what the
  site's code depends on, never for what an owner changes on the admin.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from types import MappingProxyType
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from kernel.modules import InstalledModule

_installed: Mapping[str, object] = MappingProxyType({})


def build(installed: Iterable[InstalledModule], given: Mapping[str, object]) -> dict[str, object]:
    """The site's options, checked against the modules installed.
    ValueError for anything the start can't take."""
    takes: dict[str, type | None] = {}
    for module in installed:
        kind = module.site_options
        if kind is not None and not isinstance(kind, type):
            raise ValueError(
                f"{module.id}'s SITE_OPTIONS isn't a type: it names the type of the "
                "value the site gives it (hook 12)."
            )
        takes[module.id] = kind
    checked: dict[str, object] = {}
    for module_id, value in given.items():
        if not isinstance(module_id, str):
            raise ValueError(f"OPTIONS is keyed by module id, not {module_id!r}.")
        if module_id not in takes:
            raise ValueError(
                f"OPTIONS names {module_id}, which isn't installed. "
                "Name only the modules in app/modules.py."
            )
        kind = takes[module_id]
        if kind is None:
            raise ValueError(
                f"OPTIONS names {module_id}, which takes no options "
                "(its __init__.py has no SITE_OPTIONS)."
            )
        if not isinstance(value, kind):
            raise ValueError(
                f"OPTIONS gives {module_id} a {type(value).__name__}; "
                f"it takes a {kind.__name__}."
            )
        checked[module_id] = value
    return checked


def install(checked: Mapping[str, object]) -> None:
    """What `site_options` answers, from now on: `assemble` installs it at each start."""
    global _installed
    _installed = MappingProxyType(dict(checked))


def site_options(module_id: str) -> object | None:
    """The value the site gives `module_id`, of its `SITE_OPTIONS` type, or
    None when it gives none. A module narrows it with `isinstance`."""
    return _installed.get(module_id)
