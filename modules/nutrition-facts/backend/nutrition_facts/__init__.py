"""nutrition-facts: what's in one serving of a thing on the site, laid out as
the US label is (`dev plans/contracts/nutrition-facts.md`, decision 0123).

A panel is for another module's thing, by content type and id through
`kernel.refs`, so neither requires the other. It holds a serving, one or two
sources and an amount for each nutrient entered, each marked an estimate
unless staff say it was measured. Visitors get the amounts rounded by the
label's rules (`nutrients`); the exact ones stay on the admin.

**It holds no ingredient, no amount of one, no yield and no method,** and
refuses a field it doesn't name, so a recipe can't be kept here or read back
out of it.

`SITE_OPTIONS` is `Options` (hook 12, decision 0082): the types a panel may be
for. It loads nothing from elsewhere, so `CSP` is empty.
"""

from typing import Any

from nutrition_facts.options import Options

CSP: list[tuple[str, str] | tuple[str, str, str]] = []
BOT_PROVIDER: Any = None
BODY_LIMITS: tuple[tuple[str, str, int], ...] = ()
SITE_OPTIONS = Options
