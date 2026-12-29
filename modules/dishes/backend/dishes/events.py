"""dishes' events (SPEC.md section 11): a dish or a version is gone, for a
module that points at one through `kernel.refs` to let go. dishes listens to
nothing: a deleted account's sign-offs lose its name by their foreign key,
and its export and erase are hook 7's (`privacy.py`)."""

from __future__ import annotations

import uuid

from kernel import events


@events.payload("dishes.dish.deleted", v=1)
class DishDeleted(events.Payload):
    """A dish is gone, its versions with it."""

    id: uuid.UUID


@events.payload("dishes.version.deleted", v=1)
class VersionDeleted(events.Payload):
    """One version of a dish is gone, by a save or with its dish."""

    id: uuid.UUID
