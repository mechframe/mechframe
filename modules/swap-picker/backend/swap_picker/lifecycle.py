"""swap-picker: its publishable content (kernel.lifecycle, hook 1, decision
0052): a picker is drafted and put live. module.json's `content_types` names
`swap-picker.picker` with `"lifecycle": true`."""

from __future__ import annotations

from swap_picker.models import Picker

PUBLISHABLE: tuple[type, ...] = (Picker,)
