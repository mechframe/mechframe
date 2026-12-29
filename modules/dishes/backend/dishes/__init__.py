"""dishes: what a site shows about each dish it makes (`dev plans/contracts/dishes.md`,
decision 0124).

A dish is a name, a tagline, a summary, its parts with the job each one does,
its versions, an allergen line, a picture (a render shipped in the site's
code, or a photo from media), a colour and a place in the order. It's a
private draft until someone holding `dishes.dish.sign_off` marks it
perfected: that publishes it through the kernel's lifecycle (hook 1) and
records who and when. Nothing here holds an ingredient's amount, a ratio or a
method, so a recipe can't leak through it.

`SITE_OPTIONS` is `Options` (hook 12, decision 0082): the renders, colours
and home page places the site's code names. The site draws its own pages from
`public.py` and the web's `public.ts`. It loads nothing from elsewhere, so
`CSP` is empty: a render is the site's own file and a photo media's to serve.
"""

from typing import Any

from dishes.options import Options

CSP: list[tuple[str, str] | tuple[str, str, str]] = []
BOT_PROVIDER: Any = None
BODY_LIMITS: tuple[tuple[str, str, int], ...] = ()
SITE_OPTIONS = Options
