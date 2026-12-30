"""roster's event (SPEC.md section 11): `roster.profile.deleted` goes out when
a deleted profile is gone for good, 30 days in the trash later or at Delete
forever (hook 15), for a module that points at a member (discography's
credits, featured's placements) to let go. roster listens to nothing: a
deleted account's link goes by its foreign key, and its export and erase by
hook 7 (`privacy.py`)."""

from __future__ import annotations

import uuid

from kernel import events


@events.payload("roster.profile.deleted", v=1)
class ProfileDeleted(events.Payload):
    """A member's profile is gone for good."""

    id: uuid.UUID
