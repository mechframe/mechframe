# Themes

A theme is a token set: colour, type, spacing, radius, shadow and motion. It's written once in its folder's `tokens.json` (W3C design-tokens format). `python -m tools.themes` makes its `tokens.css` and `tailwind.css` from it, and `--check` reports them stale (`tests/test_themes.py` runs it).

Every token is `--mf-<path>` in kebab case: `color.text-strong` becomes `--mf-color-text-strong`, `typography.fontFamily.display` becomes `--mf-typography-font-family-display`. A type role is a `font` shorthand plus its tracking: `font: var(--mf-type-body); letter-spacing: var(--mf-type-body-tracking)`.

The tokens sit on `[data-theme="<name>"]` alone, so a site names its theme on `<html data-theme="...">` in its `index.html`. Under `prefers-reduced-motion` every duration is 0s.

The kernel and the modules style themselves only with these tokens. A colour written as a hex, a colour function or one of CSS's named colours fails two checks. `tests/test_themes.py` reads the CSS in `kernel/web`, `harness/web` and `modules/`, and ESLint reads the TypeScript, tests aside.

| Theme | Source | Notes |
| --- | --- | --- |
| `machined-dark` | The dark drawings of MechFrame's public site (2026-12-30) | Machined Light's dark twin: the same type, spacing and corners on warm graphite. Its README says which values are the drawings' and which were derived |
| `machined-light` | `C:\DEV\machined-light-design-system` | Light, warm graphite, Ember accent; the kernel's default. Its README says where a role takes another shade than the system's own |
| `new-release` | A site's approved design (2026-12-29) | Light and flat: blocks of bright color, navy type, no drop shadows. Its README says which values are the design's and which were derived |
| `vibrant-mindz` | VM Website `design/theme/vibrant-mindz` | The Vibrant Mindz site's dark theme: every value its boards draw, plus the kernel's names as aliases |

Depth waits until a site wants it (the owner, 2026-11-18).

## Light and dark on one site

A site may offer two themes, a light one and a dark one, and let each visitor choose (decision 0148). It names both beside its own on `<html>`:

```html
<html lang="en" data-theme="machined-light" data-theme-light="machined-light" data-theme-dark="machined-dark">
```

`mechframe new --twin machined-dark` makes a site that way, and `mechframe twin machined-dark` turns it on in a site there is (`cli/README.md`). A site that names one theme stays exactly as it was.

- A visitor gets what their device asks for until they press the button, a moon or a sun. Then their choice holds in that browser. Nothing is sent to the server.
- The kernel's own header, the sign-in pages and the admin have the button. A site's own header draws `<ColorSchemeButton />` from `@/kernel`, or a part of its own on `useColorScheme()`: `{ scheme, chosen, choose }`, or null on a site with one theme.
- `data-theme` says which theme is showing, whatever the pair. A rule for one of them is `[data-theme="machined-dark"] .my-part { … }`, and a rule for any dark theme is `@container style(--mf-ext-color-scheme: dark) { … }`.
- Before turning it on, look at what isn't on the tokens: a logo or a picture drawn for a light page, and any colour the site names itself.
- A dark theme says so with `ext.color-scheme: dark`, below. The CLI goes by it, and refuses two that are both light or both dark.

## Required tokens

Every theme defines these; the kit styles itself with them. `tools/themes.py`'s `REQUIRED` is the same list, and a test holds the two equal.

| Token | What it's for |
| --- | --- |
| `color.canvas` | The page behind everything |
| `color.rail` | The admin's sidebar |
| `color.surface` | Cards, panels, the save bar |
| `color.surface-raised` | Pop-overs, menus, a nav item's hover and current state |
| `color.well` | Recessed inputs and tracks |
| `color.field` | A field's fill: an input, a select, a text area and the admin's Ctrl K box (Vibrant Mindz fills them with its page colour, Machined Light with its well) |
| `color.text` | Secondary text: an accordion's body, a stat's line, the current breadcrumb |
| `color.text-strong` | The highest contrast: titles and the admin's body text |
| `color.text-muted` | Labels, hints, table heads, inactive nav |
| `color.text-subtle` | Placeholders (but for the search box's hint, which is `color.text-muted`), the quietest text that's still text (AA on every ground) |
| `color.border` | The edges of cards, dividers, table rows, the sidebar and the top bar |
| `color.border-strong` | The edges of controls named by their words: buttons, badges, chips, the save bar |
| `color.border-control` | The edge of a field, a select and a switch's track, which nothing else outlines: at least 3:1 on every ground (WCAG 1.4.11) |
| `color.accent` | The primary action and the admin's focus ring |
| `color.accent-hover` | The primary action, hovered |
| `color.on-accent` | Text and icons on the accent |
| `color.focus` | The focus outline on the site and the sign-in and account screens |
| `color.link` | A link |
| `color.link-hover` | A link, hovered |
| `color.provider.google-fill` | Continue with Google's fill: Google's own dark button, so the same `#131314` on every theme, the ground its G is drawn on |
| `color.provider.google-edge` | That button's edge, `#8E918F` on every theme |
| `color.provider.google-words` | That button's words, `#E3E3E3` on every theme |
| `color.provider.discord-fill` | Continue with Discord's fill and edge: Discord's Blurple, `#5865F2` on every theme, the ground its white Symbol is drawn for |
| `color.provider.discord-words` | That button's words, `#FFFFFF` on every theme |
| `color.success` | A success, as text or a tone |
| `color.warning` | A warning, as text or a tone |
| `color.danger` | A danger or an error, as text or a tone |
| `color.info` | Worth knowing, nothing wrong: an info item on the dashboard, an info pill (K4.6) |
| `color.success-tint` | A success pill's tint, behind its words in `color.success` |
| `color.warning-tint` | A warning pill's tint |
| `color.danger-tint` | A danger pill's tint |
| `color.info-tint` | An info pill's tint |
| `color.neutral-tint` | A neutral pill's tint, behind its words in `color.text-muted` |
| `font.display` | The display face: big headings, the wordmark |
| `font.text` | The text face: everything else |
| `font.mono` | The code face (contract change 5) |
| `type.page-title` | A page's title |
| `type.section-title` | A card's or a section's heading |
| `type.body` | Body text |
| `type.small` | Table cells and secondary lines |
| `type.meta` | Labels, hints and counts |
| `radius.control` | Buttons and inputs |
| `radius.card` | Cards |
| `radius.pill` | Pills and chips |
| `opacity.55` | A control that can't be used yet: a disabled button, switch and chip |
| `layout.sidebar` | The admin sidebar's width |
| `motion.fast` | A quick change: colour, border, background |
| `motion.base` | An ordinary change: a transform, a panel |
| `shadow.focus-ring` | The admin's keyboard focus: a 1px line and a 4px glow of it, in the theme's ring colour (Vibrant Mindz's accent, Machined Light's `color.focus`) |
| `shadow.focus-ring-gap` | The admin's focus on a filled or pressed control (the primary button, every switch, a pressed chip, a field): a 2px gap of the page colour first |
| `shadow.focus-ring-inset` | The admin's focus drawn just inside: a row in a clipped list, a table's sideways scroller |
| `shadow.nav-current-focus` | The current nav item with focus: its 2px edge under the ring |
| `shadow.tab-current-focus` | The selected tab with focus: its 2px underline under the ring |

**Contrast**, which `tests/test_themes.py` checks token against token:
- Every text role is at least 4.5:1 on the canvas, surface, raised surface and rail; the two strongest are 4.5:1 on a well, and they and a placeholder's `color.text-subtle` on a field's fill.
- Links are 4.5:1 on the canvas and surface, and so is the on-accent colour on the accent and its hover.
- The signals are 4.5:1 on the canvas, surface and raised surface.
- The focus colour and the accent are at least 3:1 on what they sit on.
- An off switch's knob (`color.text-strong`) is at least 3:1 on its track (`color.border-control`).

Rendered contrast is checked by axe, in Playwright (`kernel/tests/e2e/parity.spec.ts`), in every theme. It checks the default rendering of every page a visitor reaches signed out: the home page, a 404 and each of the kernel's public pages. The member and admin pages join once sign-in and their screens are built (K4.5, K4.6). Text over photos or glows, and the hover and focus states, are checked by eye beside the boards as each screen is built (contract §7).

- The control edge (`color.border-control`) is at least 3:1 on the canvas, surface, raised surface and rail.
- A pill's words are 4.5:1 on its tint, laid over the canvas, surface, raised surface and rail: each theme tints its own way (Vibrant Mindz mixes the tone at 12%, Machined Light has a light tint per signal).

`color.border-strong` isn't held to 3:1: it outlines controls whose words name them (a button, a chip), which WCAG 1.4.11 doesn't ask to be outlined. A field, a select and a switch's track have no words of their own, so their edge is `color.border-control`. Playwright measures each kit control as drawn, in every theme, on the kit page (`kernel/tests/e2e/kit.spec.ts`): a field's or a switch's boundary, and a pressed chip's or a filled button's, reach 3:1 against what's behind them.

## Optional tokens

A theme names these when it wants its own; the kernel, or the module that reads one, has a fallback for each.

| Token | What it's for | Without it |
| --- | --- | --- |
| `ext.accent-text` | The accent as small words straight on the page: the heading of community's announcements, "New" over its unread messages, and words under the pointer in comments, community and reactions. A dark theme names it when its accent, a button's fill, is under 4.5:1 there, and a test holds it | `color.accent` |
| `ext.art-glow.inner` | The middle of the glow behind the sign-in pages' art | `color.focus` at 26% |
| `ext.art-glow.outer` | The same glow, 60% of the way out | `color.focus` at 10% |
| `ext.color-scheme` | The colour scheme the theme is drawn in, `light` or `dark`. The kit's date fields take it as their `color-scheme`, and Chromium draws their calendar icon for it: white lines for `dark`. On a site that offers light and dark, the whole page takes it: scrollbars, checkboxes and menus too (decision 0148). A theme names `dark` when its `color.field` is dark, and a test holds Chromium's icon to 3:1 on that fill. The pop-up calendar, and what another browser draws, aren't tested | The page's own scheme, the browser's light one unless the site sets another: black lines in Chromium |
| `ext.community-title.fit` | community's headings on a phone: how many of its own sizes "COMMUNITY" takes in the theme's display face, a number, 9.5 or less (on a phone, `9vw` beats the room from about 9.7 at 320px) | 7.5, the fallback fonts' |
| `shadow.e2`, `shadow.e3` | The player's shadows: its bar, then its volume and its video box | None |
| `shadow.lifted` | The shadow under community's cards and pickers, drawn over the page | `shadow.e3`, or none |
| `color.wash` | What's behind one of community's actions while the pointer is on it | `color.neutral-tint` |
| `radius.xs` | The corners of the player's playing bars | 6px |
| `motion.slow` | One rise of the playing bars beside an embedded song | 360ms |
| `motion.easing-in-out` | The pace of the playing bars, the player's and those | `ease-in-out` |

## Adding a theme

1. Make `themes/<name>/tokens.json`, with every required token.
2. Run `python -m tools.themes`.
3. Run `python -m pytest tests/test_themes.py`.
4. Import its `tokens.css` in the harness's pages (`harness/web/src/*.tsx`) and name it, with its canvas, in the `THEMES` of `kernel/tests/e2e/`'s `parity`, `kit`, `frame` and `sign-in` specs, so it's checked as drawn. `support.ts`'s `THEMES` stays the two whose sizes the modules' specs measure.

Copy tokens in, never whole component libraries: modules use the kernel's UI kit.
