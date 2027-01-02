"""The MechFrame kernel: the always-installed core every module depends on.

This file is the kernel's public surface (SPEC.md section 6). Modules and
sites import from `kernel` only; every other name in this package is private
and may change in any release. The surface follows semver with `__version__`.

Built so far (K1): the database, settings, module switches, crypto, errors,
rate limits, access marks and the app factory. From K2: the access
dependencies (`current_user`, `optional_user`, `require_permission`,
`require_owner_or`, `require_recent_auth`). From K3: `storage`, `email`,
`jobs`, `events`, `audit`, `notifications`, `moderation` and `server_copy`.
From K4: `Answer`, `answer`, `Id` and `When`, for every route's answer model.
The contract hooks (decision 0052): `lifecycle`, `taxonomy`, `search`, `seed`,
`bot` with its `BotProof`, `consent`, `privacy` with its `Subject`, and the
Dashboard's `attention` and `setup`. `ai` (decision 0058) and `svg`, a
model's drawing cleaned to an allowlist and made a PNG (decision 0065). For
audio-player (decision 0071): `client_address`, who a request comes from as
the rate limits read it. Hook 11 (decision 0072): `refs`, what another
module may point at. For media's videos (decision 0080): `uploads`, a file
sent from the browser straight to the bucket. Hook 12 (decision 0082):
`site_options`, what the site's code gives a module. Hook 9 (decision 0052):
`entitlements`, one lock a module puts on a thing and whichever module sold or
granted the way in opens, and `require_access`, the route dependency for it.
`people` (decision 0105): accounts and roles as a module may read them.
Hook 13 (decision 0126): `recovery`, what makes a database restored from a
copy safe to start the site on. Hook 15 (decision 0134): `revisions`, every save
of what staff write, and a trash for what they delete. `outside` (decision 0150):
asking an address a person typed, and only when it's on the public internet.
Hook 16 (decision 0153): `proof`, what the modules can show of a sale when a
buyer's bank asks. Hook 17 (decision 0154): `server_copy.Finder`, where an
address the site doesn't have went. Hook 19 (decision 0161): `server_copy.Files`,
a file a module makes, such as a feed. Hook 18 (decision 0165): `rehearsal`, what a
visitor does on the site, tried for real with nothing kept. Hook 20 (decision 0166):
`page_errors`, what broke on a page in a visitor's browser. Hook 21 (decision 0168):
`made_up`, what becomes of each column in a test copy, and `copies`, whether this is one.
"""

from kernel import (
    ai,
    attention,
    audit,
    bot,
    consent,
    copies,
    crypto,
    email,
    entitlements,
    events,
    jobs,
    lifecycle,
    made_up,
    moderation,
    notifications,
    outside,
    page_errors,
    people,
    privacy,
    proof,
    recovery,
    refs,
    rehearsal,
    revisions,
    search,
    seed,
    server_copy,
    setup,
    storage,
    svg,
    taxonomy,
    uploads,
)
from kernel.access import opt_out, public
from kernel.answers import Answer, Id, When, answer
from kernel.app import create_app
from kernel.auth.dependencies import (
    OwnerOr,
    current_user,
    optional_user,
    require_access,
    require_owner_or,
    require_permission,
    require_recent_auth,
)
from kernel.auth.sessions import device_label, session_live
from kernel.bot import BotProof
from kernel.db import Base, Database, for_saving, get_db, one_row_only
from kernel.errors import Problem
from kernel.modules import InstalledModule, Manifest, load_module, require_module
from kernel.options import site_options
from kernel.ratelimit import client_address, rate_limit
from kernel.settings import settings
from kernel.version import __version__

__all__ = [
    "Answer",
    "Base",
    "BotProof",
    "Database",
    "Id",
    "InstalledModule",
    "Manifest",
    "OwnerOr",
    "Problem",
    "When",
    "__version__",
    "ai",
    "answer",
    "attention",
    "audit",
    "bot",
    "client_address",
    "consent",
    "copies",
    "create_app",
    "crypto",
    "current_user",
    "device_label",
    "email",
    "entitlements",
    "events",
    "for_saving",
    "get_db",
    "jobs",
    "lifecycle",
    "load_module",
    "made_up",
    "moderation",
    "notifications",
    "one_row_only",
    "opt_out",
    "optional_user",
    "outside",
    "page_errors",
    "people",
    "privacy",
    "proof",
    "public",
    "rate_limit",
    "recovery",
    "refs",
    "rehearsal",
    "require_access",
    "require_module",
    "require_owner_or",
    "require_permission",
    "require_recent_auth",
    "revisions",
    "search",
    "seed",
    "server_copy",
    "session_live",
    "settings",
    "setup",
    "site_options",
    "storage",
    "svg",
    "taxonomy",
    "uploads",
]
