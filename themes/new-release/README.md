# New Release

A bright, flat theme: whole blocks of color edge to edge, near-black navy type and one very large headline, like a product launch. No gradients, no drop shadows. Navy is the main button; tomato is the second.

| File | What |
| --- | --- |
| `tokens.json` | The source. Edit only this file |
| `tokens.css`, `tailwind.css` | Made by `python -m tools.themes` |

- **From the design as drawn:** navy, navy-line, slate-200, white, tomato, magenta, the eight light blocks, both faces, the public type sizes, the page width, gutters, section spacing, the 6, 10, 20 and 24px corners, and the bounce.
- **Derived for the kernel:** the other grays, the hover shades, the four signals and their tints, the admin's type sizes, the focus shadows, and the in-out easing, which is Machined Light's. Each says so in `tokens.json` or is listed here.
- **Extra groups beyond the required tokens:** `color.brand.*` (the blocks and accents), `font.accent`, `type.hero` to `type.button`, `space.gutter`, `space.section`, `space.split`, `layout.container`, `motion.easing.bounce`.
- **Words on blocks:** navy on the eight light blocks (at least 8.2:1). Tomato and magenta as words go on white or blush only.
- **A field on a block:** edge it in navy (`color.palette.navy`) or set it in a white card. `color.border-control` is 3:1 on the kernel's own grounds, but a little under it on pink, peach and lilac (2.7:1 at the least). No one shade is both 3:1 on pink and 3:1 under a switch's navy knob.
- **Fonts:** Hanken Grotesk at 400, 600, 700 and 800, and Fraunces italic at 400, latin. The theme names them; the site ships the files.
