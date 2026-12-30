"""The harness's jobs worker as a process of its own (decision 0035):

    python -m harness.worker

The harness's web app runs a worker in its own process already
(JOBS_IN_WEB, on by default); run this one with JOBS_IN_WEB=false on the web
app to try the set-up a site with heavy jobs uses. Run
`python -m harness.migrations upgrade` first. Ctrl-C stops it once its
running jobs finish.
"""

from __future__ import annotations

from harness.options import OPTIONS
from harness.registry import discover
from kernel.server_copy import SitePages
from kernel.worker import create_worker, serve


def main() -> int:
    # The harness has no pages of its own: only its modules'.
    return serve(create_worker(modules=discover(), options=OPTIONS, site=SitePages()))


if __name__ == "__main__":
    raise SystemExit(main())
