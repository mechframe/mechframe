# Machined Dark

Machined Light's dark twin: warm graphite with the same Ember accent, from the dark drawings of MechFrame's public site (2026-12-30). Its type, spacing, corners, motion and sizes are Machined Light's, value for value. It defines every token Machined Light does, which a test holds, so a site can offer the two and let its visitors choose (decision 0148; "Light and dark on one site" in `themes/README.md`).

| File | What |
| --- | --- |
| `tokens.json` | The source. Edit only this file |
| `tokens.css`, `tailwind.css` | Made by `python -m tools.themes` |

## The drawings' values

| Kernel token | Here |
| --- | --- |
| `color.canvas` | `#171614` |
| `color.surface`, `rail`, `field` | `#1F1E1B` |
| `color.surface-raised`, `well` | `#2B2926` |
| `color.text-strong`, `text`, `text-muted`, `text-subtle` | `#F6F5F2`, `#DAD8D2`, `#BBB8B0`, `#A5A29A` |
| `color.border`, `border-strong`, `border-control` | `#35332F`, `#4A4741`, `#8B877D` |
| `color.link`, `link-hover` | ember-300, ember-200 |
| `color.focus` | ember-500 |
| `color.success` on its tint | `#8FE0B8` on `#113D2A` |
| `color.danger` | `#F09A94` |
| `color.warning-tint` | `#4A3410` |

## What was derived, and why

| Kernel token | Here | Why |
| --- | --- | --- |
| `color.accent` | ember-550 `#D23F12` | The drawings fill a button with ember-600, which is 2.8:1 on the raised surface. The current page's line there has to reach 3:1, and this does. White on it is 4.7:1 |
| `color.accent-hover` | ember-700 | One step darker, as in Machined Light |
| `color.warning` | `#F0C781` | The drawings' amber words, a shade stronger, so a warning doesn't read as plain text |
| `color.danger-tint` | `#501E1D` | Danger's own hue, as dark as the drawings' other tints |
| `color.info` on its tint | `#99C0F8` on `#173053` | The drawings have no info note. Machined Light's hue, as light and as dark as the other signals |
| `color.neutral-tint` | `#35332F` | The drawings' line, lighter than the raised surface, so a grey pill shows there too |
| `shadow.*` | black, deeper | Machined Light's warm shadows don't show on graphite |
| `shadow.focus-ring` and its forms | the same ring, its glow at 40% | At Machined Light's strength the glow is nearly unseen here |
| `ext.accent-text` | ember-300 | The accent as small words on the page. The accent itself is 3.8:1 there, and any lighter it couldn't carry a button's white words |
| `ext.color-scheme` | `dark` | The browser draws its own parts, a date field's icon among them, for a dark page |

`tests/test_themes.py` holds each pair of these to WCAG AA, as every theme's.
