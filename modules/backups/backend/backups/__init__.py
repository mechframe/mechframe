"""backups: the backend package (`dev plans/contracts/backups.md`; decision 0127).

The site won't start on a second store that is one of its own buckets: every
copy would go with the thing it's a copy of, and clearing old copies would
clear the site's files. The check is here because this is what every start
reads first. It reads the environment alone, where the six variables are;
`store.problems` checks again before each copy, against the site's settings
wherever they came from.
"""

import os

from backups.store import BUCKET, is_the_site_s_own

if is_the_site_s_own(
    os.environ,
    endpoint=os.environ.get("STORAGE_ENDPOINT_URL", ""),
    private=os.environ.get("STORAGE_BUCKET", ""),
    public=os.environ.get("STORAGE_PUBLIC_BUCKET", ""),
):
    raise RuntimeError(
        f"Refusing to start: {BUCKET} is one of the site's own buckets, so a copy there goes "
        "when the site's files do. Make a bucket for the copies alone, with another company."
    )
