"""A module's part of Settings (the slot `admin.settings.section`) whose fields the
Site tab's one Save sends asks which value to keep when someone else saved first.

The Site tab says "Choose which values to keep" for any section; the choice itself
is each section's own `SaveConflict`, and five had none."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _sections() -> dict[str, str]:
    """Each module's settings section, by its path: the source of the component it draws."""
    found = {}
    for binding in (ROOT / "modules").glob("*/web/module.web.ts"):
        slot = re.search(r'"admin\.settings\.section": \[(.*?)\]', binding.read_text("utf-8"), re.S)
        if slot is None:
            continue
        for lazy in re.findall(r'import\("\./([^"]+)"\)', slot.group(1)):
            path = binding.parent / f"{lazy}.tsx"
            found[path.relative_to(ROOT).as_posix()] = path.read_text("utf-8")
    return found


def test_a_section_the_site_tab_saves_asks_which_values_to_keep() -> None:
    sections = _sections()
    assert "modules/licensing/web/pages/LicensingSettings.tsx" in sections
    # One that never sets a field of its form saves by itself, as social's token does.
    saved = {path: text for path, text in sections.items() if "form.set(" in text}
    assert len(saved) >= 6
    assert [path for path, text in sorted(saved.items()) if "<SaveConflict" not in text] == []
