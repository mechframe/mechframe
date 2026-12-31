"""galleries: its publishable content (kernel.lifecycle, hook 1, decision 0052):
an album is drafted, scheduled and published. module.json's `content_types`
names `galleries.album` with `"lifecycle": true`."""

from __future__ import annotations

from galleries.models import Album

PUBLISHABLE: tuple[type, ...] = (Album,)
