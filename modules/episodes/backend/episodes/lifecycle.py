"""episodes: its publishable content (kernel.lifecycle, hook 1, decision 0052):
an episode is drafted, scheduled and published. module.json's `content_types`
names `episodes.episode` with `"lifecycle": true`."""

from __future__ import annotations

from episodes.models import Episode

PUBLISHABLE: tuple[type, ...] = (Episode,)
