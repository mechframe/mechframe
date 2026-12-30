---
feature: The swap-picker module, a section where a visitor picks one of 2 to 6 choices (a base, a swap) and the section's picture, color and words change with it, the choice's allergen line among them. The site's code says where each picker goes and draws it; staff fill it in
status: approved
approved: 2026-12-29, the owner, with its merge ("Yes, merge when checks pass"), on the recommended answers in §8
plan: asked for by the owner for a food site built on MechFrame (2026-12-29); not on `docs/plans/module-roadmap.md` before this
changed: 2026-12-29, on the asking project's review (renders with a blink frame, headings on the notes and the allergen line, the dish's own allergen line beside the choice's, a flag when the dish changes later, and the prompt's words), then as built (what a publish sends, two more refusals, what the hook answers)
pr: one, swap-picker 0.1.0, after the kernel's `Ref` fields (below); its number read from GitHub after the push; decision 0122; migration `swap_picker_0001`
---

# Contract: `swap-picker`

## 1. Goal

A page shows "Pick your base" with a few choices. Pressing one changes the picture, the color and the words, and says which allergens apply to that choice. Staff change the choices from a phone with no deploy. The words about allergens never go live unapproved and are never worked out by the software.

**Next to `dishes`:** a dish's versions are facts on that dish's page: a name and what it changes. A picker is a section of any page: pictures, colors and notes around a choice. They overlap where a choice is one of a dish's versions, so a choice may link to it (below). Neither module requires the other.

## 2. Interfaces

### The kernel, build `0.1.0-dev.12` (its own PR, first; decision 0125)

Hook 11's `refs.Ref` gets two optional fields, and nothing changes for a module that gives neither (SPEC 1.1, sections 6 and 7):
- `caution: str | None`: words whoever points at the thing should keep in sight, such as a dish's allergen line;
- `changed: datetime | None`: when what the site shows of it last changed, or None when its module doesn't say.

`dishes` gives both from 0.1.1: the dish's allergen line, and when it was last signed off, for a dish and each of its versions. Until then a picker works the same, with no dish's line and no flag.

### swap-picker 0.1.0 (requires the kernel `^0.1.0-dev.12` and `media`; decision 0122)

**Where a picker goes is the site's code's to say** (hook 12), since one of its pages draws each:

```python
from swap_picker.public import Color, Options, Place, Render

OPTIONS: dict[str, object] = {
    "swap-picker": Options(
        places=(Place("base", "the home page, under Pick your base"),),
        colors=(Color("mint", "Mint", "#bfe8d0"),),
        renders=(Render("oat-base", "Oat base", "/renders/oat.webp", 1200, 900,
                        alt="A round loaf, whole", blink="/renders/oat-blink.webp"),),
    ),
}
```

A render is a picture drawn for the site and shipped in its code, as `dishes` takes them, and with the same fields, so a site can list its renders once and give them to both. A color is a name, as in `dishes`: the site maps `mint` to its own theme token, and the hex only paints the admin's swatch. With no colors given, the editor leaves the color out.

**A picker** (content type `swap-picker.picker`), one for each place: `title` (120), `lead` (300, optional), `choices` in order, the lifecycle's draft or published, and `version`, which every save, publish and take-down moves.

**A choice**, up to 6:

| Field | What it holds |
|---|---|
| `name` | 1 to 60 characters |
| `picture` | one of the site's renders, or a photo from the library, transparent or not; either with an optional second frame, `blink`, a photo's of exactly the same size |
| `color` | one of the site's color names, or none |
| `notes` | up to two, each a line of up to 160 with an optional heading of up to 40, such as what changes and what it's like |
| `allergens` | the allergen line, up to 500, with an optional heading of up to 40 |
| `about` | the thing it is, `{type, id}` as `kernel.refs` names it (a dish's version), or none |

The first choice is the one picked when the page opens.

**Allergens, the rule:** each choice's line is written by a person and covers everything in what the visitor would get with that choice, not only the swapped part. The module never adds lines together, never takes one away and never guesses. An empty line isn't "none": a picker with one can't go live. The editor asks for "the major nine, plus anything else you flag", and offers no ready-made words.

**When a choice is a dish's version,** the editor shows the dish's own allergen line beside the choice's, and so does "Put it live". It shows both and compares nothing: a dish's line covers all its versions, so the two are meant to differ.

**When that dish changes later,** the live picker is flagged: on its row, in its editor, and under "Needs you" on the Dashboard for whoever may put one live. It stays up, since taking it down is a person's call. "It's still right" clears the flag, and so does saving the picker. What's kept is the dish as it was on that person's screen, so a change made while they were reading flags it again.

**Permissions**, as `dishes` splits them, so a site can keep going live to one person:
- `swap-picker.picker.manage`: "Edit draft pickers, and take one down" (admin, editor).
- `swap-picker.picker.publish`: "Put a picker live, and change one that's live" (no role by default: owners alone, until an owner gives it to a role).

**To go live** a picker needs a title and 2 to 6 choices, each with a name, a picture that's there and an allergen line; otherwise 422 `swap-picker.not_ready`, naming each thing missing. A live one is held to the same on every save, but for a photo that has since gone from the library, so a wrong word can still be put right. The two notes and the color aren't needed.

**HTTP** (`/api/swap-picker`):
- `GET /pickers/{place}` (public) → `LivePicker {place, title, lead, choices: [{id, name, picture, color, notes: [{heading, text}], allergens: {heading, text}, about: {type, id, title, path} | null}]}`, or `{empty: true}` while the place has none on the site, a draft included (0.1.1: a 404 there was an error in the browser's console at every visit), and 404 `swap-picker.picker_not_found` for a place the code doesn't name. `picture` is `dishes`' shape exactly: `{kind, id, url, srcset, width, height, alt, decorative, blink}`, so one component draws both. A live picker is cached for a minute, an empty place not at all.
- `GET /admin/pickers` (either permission) → `{places: [{place, name, where, picker}], renders, colors}`: every place the code names, with its picker or none, any picker whose place the code has dropped (its `where` null), and what a choice may have. Each linked choice carries its thing's `caution`, `changed` and whether that's after the picker was last approved.
- `PUT /admin/pickers/{place}` (`manage`; and `publish` for a live one) `{version, title, lead, choices}`: the whole picker, made at its first save (`version` 0). A choice sent with its `id` is changed in place, and its `about` is `{type, id, seen}`, `seen` being the thing's `changed` as it was read.
- `POST /admin/pickers/{place}/publish` (`publish`) `{version, seen}`: what the signer read, or 409; `seen` is `{<choice id>: <its thing's changed, or null>}`. `POST …/still-right` (`publish`), the same body, clears the flag. `POST …/unpublish` (either). `DELETE /admin/pickers/{place}` (`manage`), for a draft.
- `GET /admin/about?type=&q=&cursor=` → things a choice may be.

Refusals: 409 `swap-picker.changed` (with the picker as it is now, or null once it's deleted), `swap-picker.live`, `swap-picker.not_live` and, since 0.1.2, `swap-picker.place_taken` (one restored to a place with a new picker); 403 `swap-picker.needs_publish`; 422 `swap-picker.not_ready`, `.unknown_place`, `.unknown_color`, `.unknown_render`, `.image_not_found`, `.blink_size`, `.about_not_found`, `.unknown_choice`, and the schema's own.

**For the site's pages:**
- **Web**, `@/modules/swap-picker/public`:
  - `useSwapPicker(place)` → `{picker, picked, isPending, error, groupProps, choiceProps(choice), panelProps}`, which draws nothing: the site's page spreads the props on its own buttons and panel, and gets arrow keys, focus and a screen reader's words right without writing them;
  - `<SwapPicker place />`, a plain one drawn in the theme's tokens, for a site with no design of its own yet. It's drawn with `data-color="mint"`, for the site's CSS to color.
- **Backend**, `swap_picker.public`: `words(db, place)`, every choice with its notes and allergen line, for the server copy of the page that draws it, so a reader without scripts sees them all; `picker(db, place)`, as the public read answers it; and `Options`, `Place`, `Color` and `Render`.

**Hooks:** lifecycle, item references (a choice's `about` is asked of `kernel.refs`; the module offers no type of its own, since a picker has no page), the Dashboard's "Needs you" and the seed. No public pages, search, settings, events, jobs or host variables, and nothing about a person.

**Admin screens**, one column at 390 px, under Content: **`/admin/swap-picker`** lists the places ("Base, on the home page, under Pick your base") with a pill: Not set up, Draft or Live. **`/admin/swap-picker/<place>`** is the editor: the title and lead; the choices, each opened to edit, added, moved up or down and removed; then what's still missing, and "Put it live", which shows every choice's name and allergen line once more. Someone without `publish` reads a live picker and is told why it can't be edited. Since 0.1.2, History brings an earlier save back and Delete goes to Trash for 30 days (hook 15, `revisions.md`).

## 3. Data

Branch `swap-picker`, migration `swap_picker_0001`. `swap_picker_picker` (`id`, `place` unique, `title`, `lead`, the lifecycle's three, `version`, `created_at`, `updated_at`) and `swap_picker_choice` (`id`, `picker_id` CASCADE, `position`, `name`, `render`, `image_id`, `blink_image_id`, `color`, `notes`, `allergens_heading`, `allergens`, `about_type`, `about_id`, `about_seen`). Pictures are placed with `media.use`.

## 4. Files

The kernel's PR: `refs.py`, SPEC 1.1, decision 0125 and the build's step. Then `modules/swap-picker/` whole, decision 0122, the harness's options and the generated files.

## 5. Out of scope

- Picking two things at once (a base and a swap), and anything worked out from the pair.
- Buying the choice, saving it, or a link that opens the page with one picked.
- Amounts and ratios. No field holds one, and an unknown field is refused.

## 6. Limits to know

- **Two places say what's in one food:** a dish's allergen line, and a choice's. The module puts them side by side and says when the dish has changed; a person decides whether both are right.
- The module makes sure there's an allergen line, not that it's right.
- Someone could still type an amount into a note.
- A place needs the site's code to draw it, so a new one is a deploy.
- The public read is cached for a minute, so a picker taken down can show for up to a minute more.
- The plain `SwapPicker` doesn't draw the blink frame; a page of the site's own can.

## 7. Acceptance

1. A draft, or a picker with one choice or a blank allergen line, is never public.
2. Without `publish`, putting one live is 403, and so is changing a live one; taking it down works.
3. A publish sent with a stale `version` publishes nothing.
4. From the keyboard, arrows move the choice and a screen reader hears the new name and allergen line; with reduced motion nothing animates.
5. The server's words hold every choice, not only the first.
6. A live picker whose dish has changed since is flagged, stays public, and is clear again once approved; a dish moved in the order flags nothing.
7. The module works, and its tests pass, with no `dishes` installed.

## 8. Answers taken, each easy to change before a site counts on it

1. **One picker for each place the code names,** such as a section of the home page. The asking project confirmed it (2026-12-29): one picker, on the home page. A picker on every dish's page would be other tables, later.
2. **The visitor picks one choice at a time.** Combining a base with a swap would mean adding allergen lines up, which this module refuses to do.
3. **Colors come from the site's code,** as in `dishes`.
