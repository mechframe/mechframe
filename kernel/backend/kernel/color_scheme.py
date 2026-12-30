"""Light and dark, for a site that offers both (SPEC.md section 8, decision 0148).

A site names one theme on `<html data-theme="...">`. One that offers a visitor
the choice names two more there, its light one and its dark one:

    <html lang="en" data-theme="machined-light"
          data-theme-light="machined-light" data-theme-dark="machined-dark">

`data-theme` is what a page starts with, and what a reader that runs no script
gets. `SCRIPT` then puts the visitor's own in its place before anything is
painted: the one they chose here (kept in their browser, never sent), else the
one their device asks for. The server writes it into the page's head, since a
script of the build's own runs after the first paint, and lets it past the
site's policy by its hash alone. After that the web app keeps it
(`kernel/web/src/scheme/colorScheme.ts`), by the same rule: a test runs the
two side by side (`colorScheme.test.tsx`).

A site that names one theme gets no script, no hash and the same bytes as before.
"""

from __future__ import annotations

import re

#: Where the browser keeps the choice: "light", "dark" or nothing. `colorScheme.ts` has it too.
KEY = "mf-color-scheme"

SCRIPT = (
    "(function(){var d=document.documentElement.dataset,k=null;"
    f'try{{k=localStorage.getItem("{KEY}")}}catch(e){{}}'
    'if(k!=="light"&&k!=="dark")'
    'k=matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light";'
    'd.theme=k==="dark"?d.themeDark:d.themeLight})()'
)

_TAG = re.compile(r"<html\b[^>]*>", re.IGNORECASE)


def _named(tag: str, attribute: str) -> str:
    found = re.search(rf"""\s{attribute}\s*=\s*(?:"([^"]*)"|'([^']*)')""", tag, re.IGNORECASE)
    return (found.group(1) or found.group(2) or "").strip() if found else ""


def offered(shell: str) -> bool:
    """Whether the shell's `<html>` names a light theme and a dark one. Raises
    ValueError for one without the other, or a `data-theme` that's neither: the
    page would start in a theme nobody could go back to."""
    tag = _TAG.search(shell)
    if tag is None:
        return False
    light, dark = _named(tag.group(), "data-theme-light"), _named(tag.group(), "data-theme-dark")
    if not light and not dark:
        return False
    if not light or not dark or light == dark:
        raise ValueError(
            "index.html's <html> offers light and dark with two themes, data-theme-light and "
            f"data-theme-dark; it names {light or 'none'} and {dark or 'none'}."
        )
    first = _named(tag.group(), "data-theme")
    if first not in (light, dark):
        raise ValueError(
            f"index.html's <html> offers {light} and {dark}, and starts in "
            f"data-theme={first or 'none'}: name one of the two."
        )
    return True
