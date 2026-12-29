"""nutrition-facts: its publishable content (kernel.lifecycle, hook 1,
decision 0052): a panel is drafted and put live. module.json's `content_types`
names `nutrition-facts.panel` with `"lifecycle": true`."""

from __future__ import annotations

from nutrition_facts.models import Panel

PUBLISHABLE: tuple[type, ...] = (Panel,)
