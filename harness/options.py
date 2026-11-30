"""What the harness's code gives its modules (hook 12, decision 0082), as a
site's `backend/app/site/options.py` does: one value by module id, handed to
the processes the harness starts for a person (`harness.main`,
`harness.worker` and `harness.seed`).

The test app (`harness.testing.build_test_app`, the suites' and the end-to-end
server's) gives none unless a suite passes `options=`, so a suite that makes
its own players on Players still can.
"""

from __future__ import annotations

OPTIONS: dict[str, object] = {}
