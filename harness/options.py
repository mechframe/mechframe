"""What the harness's code gives its modules (hook 12, decision 0082), as a
site's `backend/app/site/options.py` does: one value by module id, handed to
the processes the harness starts for a person (`harness.main`,
`harness.worker` and `harness.seed`).

The test app (`harness.testing.build_test_app`, the suites' and the end-to-end
server's) gives none unless a suite passes `options=`, so a suite that makes
its own players on Players still can.

The harness names one player, as a site names its (featured 0.2.0): its homepage
Spotlight of discography's tracks, which `/featured.html?slot=spotlight` reads.
"""

from __future__ import annotations

from featured.public import Player, Players

OPTIONS: dict[str, object] = {
    "featured": Players(
        (
            Player(
                "spotlight",
                "Spotlight",
                ("discography.track", "youtube"),
                "the harness's /featured.html?slot=spotlight",
                kinds=(("music-video", "Music video"),),
                on_dashboard=True,
            ),
        )
    ),
}
