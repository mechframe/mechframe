"""swap-picker: a section where a visitor picks one of 2 to 6 choices, and its
picture, colour and words change with it, the choice's allergen line among
them (`dev plans/contracts/swap-picker.md`, decision 0122).

The site's code names each place a picker goes and its own page draws it;
staff fill it in, with no deploy. Every choice's allergen line is written by
a person: nothing here adds two lines together, takes one away or guesses,
and a picker with a blank one can't go live.

`SITE_OPTIONS` is `Options` (hook 12, decision 0082): the places, colours and
renders. It loads nothing from elsewhere, so `CSP` is empty.
"""

from typing import Any

from swap_picker.options import Options

CSP: list[tuple[str, str] | tuple[str, str, str]] = []
BOT_PROVIDER: Any = None
BODY_LIMITS: tuple[tuple[str, str, int], ...] = ()
SITE_OPTIONS = Options
