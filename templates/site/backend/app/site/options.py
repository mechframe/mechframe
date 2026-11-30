"""What this site's code gives its modules (MechFrame's hook 12, decision 0082).

Some choices are the code's, not the owner's: which players featured holds
and where on the site each one shows, say, since a page of this site draws
each. A module that takes them names its type in its `MODULE.md`; give its
value here, by module id. `app/main.py`, `app/worker.py`, `app/seed.py` and
`app/owner.py` each start with `OPTIONS`, and the start refuses an id that
isn't installed, a module that takes none, or a value that isn't its type.

    from featured.public import Player, Players

    OPTIONS: dict[str, object] = {
        "featured": Players(
            (Player("spotlight", "Spotlight", ("discography.track",), shows_on="the homepage"),)
        ),
    }

What the owner changes on the admin isn't an option: it's a module's settings.
"""

from __future__ import annotations

OPTIONS: dict[str, object] = {}
