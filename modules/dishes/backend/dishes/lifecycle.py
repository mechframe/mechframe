"""dishes: its publishable content (kernel.lifecycle, hook 1, decision 0052).
A dish is a draft or published, never scheduled: a sign-off is given now."""

from __future__ import annotations

from dishes.models import Dish

PUBLISHABLE: tuple[type, ...] = (Dish,)
