"""What the harness's code gives its modules (hook 12, decision 0082), as a
site's `backend/app/site/options.py` does: one value by module id, handed to
the processes the harness starts for a person (`harness.main`,
`harness.worker` and `harness.seed`).

The test app (`harness.testing.build_test_app`, the suites' and the end-to-end
server's) gives none unless a suite passes `options=`, so a suite that makes
its own players on Players still can.

The harness names one player, as a site names its (featured 0.2.0): its homepage
Spotlight of discography's tracks, which `/featured.html?slot=spotlight` reads.

And what a dish may have (dishes 0.1.0): two renders, drawn for the harness in
`harness/web/public/renders/`, three colors and two places on a home page. The
end-to-end server gives these too, so its specs choose a render the way a
person does (`modules/dishes/tests/e2e/dishes.spec.ts`).

And where a picker goes (swap-picker 0.1.0): four places, each drawn at
`/swap.html?place=<key>` and enough for the browser tests that run side by side
to have one each, whose choices may have the same renders and colors,
listed once and made into each module's own.

And its guides (docs 0.1.0): `harness/guides/`, about a kettle, which use
everything a guide may have between them. The end-to-end server gives them too.
"""

from __future__ import annotations

from pathlib import Path

from dishes.public import Color, Place, Render
from dishes.public import Options as Dishes
from docs.public import Docs, Folder, Section
from featured.public import Player, Players
from swap_picker.public import Color as SwapColor
from swap_picker.public import Options as SwapPicker
from swap_picker.public import Place as SwapPlace
from swap_picker.public import Render as SwapRender

#: What a dish may have, for the harness's app and the end-to-end server's.
DISHES = Dishes(
    renders=(
        Render(
            "tart",
            "Tomato tart",
            "/renders/tart.svg",
            1200,
            900,
            alt="A round tomato tart seen from above",
            blink="/renders/tart-blink.svg",
        ),
        Render("bowl", "Bowl of broth", "/renders/bowl.svg", 900, 900, alt="A bowl of broth"),
    ),
    colors=(
        Color("mint", "Mint", "#bfe8d0"),
        Color("butter", "Butter", "#f7e3a1"),
        Color("berry", "Berry", "#e7b3c8"),
    ),
    home=(Place("wide", "Wide tile"), Place("small", "Small tile")),
)

#: Where a picker goes, and what its choices may have, for the same two.
SWAP_PICKER = SwapPicker(
    places=(
        SwapPlace("base", "the harness's /swap.html?place=base"),
        SwapPlace("topping", "the harness's /swap.html?place=topping"),
        SwapPlace("sauce", "the harness's /swap.html?place=sauce"),
        SwapPlace("side", "the harness's /swap.html?place=side"),
    ),
    colors=tuple(SwapColor(each.key, each.label, each.swatch) for each in DISHES.colors),
    renders=tuple(
        SwapRender(
            each.key, each.label, each.src, each.width, each.height, alt=each.alt, blink=each.blink
        )
        for each in DISHES.renders
    ),
)

#: The harness's guides, at /docs, for the same two.
DOCS = Docs(
    folder=Path(__file__).resolve().parent / "guides",
    menu=(
        Section("Start here", ("install", "first-cup")),
        Section("Parts", (Folder("parts"),)),
    ),
    edit="https://example.com/kettle/kettle/edit/main/guides/{file}",
    moved={"setup": "install", "parts/flute": "parts/whistle"},
)

OPTIONS: dict[str, object] = {
    "dishes": DISHES,
    "docs": DOCS,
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
    "swap-picker": SWAP_PICKER,
}
