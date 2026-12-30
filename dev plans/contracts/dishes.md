---
feature: The dishes module, what a site shows about each dish it makes: its name, tagline and summary, its parts with the job each one does, its versions, its allergen line, its picture, colour and place in the order. A dish stays a private draft until someone holding the sign-off permission marks it perfected, which publishes it and records who and when. The module holds no amounts, so a recipe can't leak through it. The site's own code draws the pages
status: approved
approved: 2026-12-29, the owner, with its merge ("Yes, merge when checks pass")
plan: asked for by the owner for a food site built on MechFrame (2026-12-29); not on `docs/plans/module-roadmap.md` before this
pr: #324, dishes 0.1.0; decision 0124; migration `dishes_0001`
---

# Contract: `dishes`

## 1. Goal

A site shows the dishes it's known for: what each one is, what it's made of and what each part is there to do, which versions exist, and what someone with an allergy must know. The owner adds and edits dishes from a phone. Nothing shows until the person the site trusts with it marks the dish perfected, and nothing on a dish that's showing changes without them either.

**What it never holds:** an ingredient's amount, a ratio, a temperature, a time or a method. No table has a column for one, no body takes one (an unknown field is refused, 422) and no answer gives one.

**Next to `recipes`** (the roadmap, wave 3b): `dishes` says what a dish is, `recipes` will say how it's made. They stay two modules. `recipes` may point at a dish through `kernel.refs`; `dishes` never grows amounts (decision 0124).

## 2. Interfaces

### dishes 0.1.0 (requires the kernel and `media`)

**A dish** (content type `dishes.dish`, "Dish"):

| Field | What it holds |
|---|---|
| `name` | 1 to 80 characters, one line |
| `slug` | its address, made from the name and editable until its first sign-off; fixed after, so links to it keep working |
| `tagline` | up to 160, one line |
| `summary` | up to 600, plain text, line breaks kept |
| `parts` | up to 12, in order: `name` (80), `job` (160, what it's there to do) and its own `picture` or none |
| `versions` | up to 12, in order: `name` (80) and `change` (200, what it changes), each with an `id` of its own that every save keeps |
| `allergens` | the allergen line, up to 500, plain text |
| `picture` | a bundled render or a photo from `media`, each with an optional second frame, `blink` |
| `color` | the key of one of the colours the site's code names, or none |
| `home` | the key of one of the site's home page places (`wide`, `small`), or none |
| `position` | its place in the order, set by moving it |
| `version` | counts the dish's saves, sign-offs and take-downs, sent back with each save and sign-off |

**A picture** is one of two:
- **a render**, drawn for the site and shipped in its code: named by its key from the site's options (below);
- **a photo**, an image in the media library, with an optional second one as its `blink`, of exactly the same width and height. The library keeps a PNG's or a WebP's transparency already.

**What the site's code gives it** (hook 12, `backend/app/site/options.py`), each optional:

```python
from dishes.public import Color, Options, Place, Render

OPTIONS: dict[str, object] = {
    "dishes": Options(
        renders=(
            Render("tomato-tart", "Tomato tart", "/renders/tomato-tart.webp", 1200, 900,
                   alt="A tomato tart, whole", blink="/renders/tomato-tart-blink.webp"),
        ),
        colors=(Color("mint", "Mint", "#bfe8d0"),),
        home=(Place("wide", "Wide tile"), Place("small", "Small tile")),
    ),
}
```

- A render's file sits in the site's `web/public/`, so its address never changes: a file imported by the web code gets a new name with each build.
- A colour is a name, never a value the page prints: the site maps `mint` to its own theme token, and `swatch` only paints the admin's choice.
- With no options the module works on photos alone, and the editor leaves the colour and the home page place out.

**Permissions:**
- `dishes.dish.manage`: "Add dishes, edit drafts, set the order and the home page, and take a dish down" (admin, editor).
- `dishes.dish.sign_off`: "Mark a dish perfected, which publishes it, and change one that's published" (no role by default: owners alone, until an owner gives it to a role).

**The sign-off:**
- A draft is signed off as its signer read it: the body carries its `version`, and a stale one is 409 `dishes.changed` with the dish now. Signing off and taking down each move `version`, so an old sign-off sent again can't put back a dish that was taken down, and words written on a draft someone signed off meanwhile are never saved onto the site unseen: the editor keeps them and says so.
- It needs a summary, a picture that's there and an allergen line; otherwise 422 `dishes.not_ready`, naming each one missing.
- It publishes the dish through the kernel's lifecycle, and keeps `signed_off_by` and `signed_off_at`. The table refuses a published dish without a sign-off, and any scheduled one.
- **A published dish** is changed only by someone holding both permissions, and each such save is their sign-off too: the record always names who approved what's showing now. A save can't take away one of the same three things; a picture the site's code or the library has dropped since doesn't hold up a save to another field, such as a corrected allergen line. Its home page place and its order aren't its content, so `manage` alone changes those.
- **Taking it down** makes it a draft again and ends the sign-off. Either permission does it, so anyone who finds a wrong allergen line can pull the page at once.
- Every sign-off, change and taking down is in the audit log, by dish id and field names, never the words.

**HTTP** (`/api/dishes`, behind `require_module("dishes")`).

Public reads, published dishes only:
- `GET /dishes?home=` → `{items: [DishCard]}`, all of them in their order (a site holds 200 dishes at most); `home=true` gives only those with a home page place.
  - `DishCard` is `{id, slug, name, tagline, summary, color, home, picture: DishPicture | null, path}`.
  - `DishPicture` is `{kind: "render" | "photo", id, url, srcset, width, height, alt, decorative, blink: {url, srcset, width, height} | null}`: one shape for both, so a page draws them the same way. `id` is the render's key or the image's id, and `srcset` is empty for a render. It's null only when the library or the site's code lost the picture.
- `GET /dishes/{slug}` → `LiveDish`, a `DishCard` plus `parts: [{name, job, picture}]`, `versions: [{id, name, change}]` and `allergens`. A draft, or no such dish, is 404 `dishes.dish_not_found`.
- Neither says who signed a dish off, or when.

Admin (`manage` or `sign_off` reads; the rest as each says):
- `GET /admin/dishes` → `{items: [AdminDish]}`, every dish in order.
- `GET /admin/dishes/{id}` → `AdminDish`: every field but its place, which is the list's own order, `choice` beside each picture (what a save sends back), `status` (`draft` or `published`), `signed_off: {by: {id, name} | null, at} | null`, `missing` (what a sign-off still needs), `slug_fixed`, `version`, `updated_at` and `path` (null while it's a draft).
- `GET /admin/preview/{slug}` → `DishPreview`, the dish at that address as `LiveDish` gives it, a draft too, plus `draft`. A draft may still lack its summary, picture or allergen line.
- `GET /admin/choices` → `{renders, colors, home}`, what the site's code names.
- `POST /admin/dishes` (`manage`) `{name, slug?}` → 201 `AdminDish`, a draft, last in the order.
- `PATCH /admin/dishes/{id}` (`manage`; and `sign_off` for a published one) `{version, ...any field}`. `parts` and `versions` are sent whole: a version sent with its `id` is changed in place, one without is new, and one left out is deleted. A picture is `{render}` or `{image_id, blink_image_id?}`, and null clears it.
- `PUT /admin/order` (`manage`) `{ids}`: every dish once, else 422 `dishes.order_mismatch`.
- `POST /admin/dishes/{id}/sign-off` (`sign_off`) `{version}` and `POST /admin/dishes/{id}/take-down` (either) → `AdminDish`.
- `DELETE /admin/dishes/{id}` (`manage`) → 204, for a draft. A published one is 409 `dishes.published`: take it down first.

Refusals: 403 `kernel.forbidden` and `dishes.signed_off` (a published dish changed without `sign_off`); 409 `dishes.changed`, `dishes.slug_taken`, `dishes.slug_fixed` and `dishes.published`; 422 `dishes.not_ready`, `dishes.image_not_found`, `dishes.blink_size`, `dishes.unknown_render`, `dishes.unknown_color`, `dishes.unknown_home`, `dishes.order_mismatch`, `dishes.unknown_version`, `dishes.too_many`, and the schema's own.

**For the site's pages:**
- **Web**, `@/modules/dishes/public`: `useDishes({ home? })`, `useDish(slug)`, `<DraftNote>`, `DISHES` (`/dishes`), `dishPath(slug)`, and the types `DishCard`, `LiveDish`, `DishPreview`, `DishPicture`, `DishPart` and `DishVersion`.
- **Backend**, `dishes.public`: `dish_cards(db, home=False)`, `dish(db, slug)`, the server copy's `page(db, slug)`, `list_page(db)` and `entries(db)` (below), and `Options`, `Render`, `Color` and `Place`. A site's own server copy reads its home page's dishes with the first.
- **The site draws `/dishes` and `/dishes/:slug`** (its `defineSite` routes), as it does shop's pages. The module's web has none, and no `nav.public` link.

**A draft on the site's own page.** Whoever holds `manage` or `sign_off` opens a draft at the address it will have, `/dishes/<slug>`, and the site's page draws it as visitors will see it, allergen line included, before anyone signs it off:
- `useDish(slug)` asks the public read first. When that answers 404 and the person holds either permission, it asks `GET /admin/preview/{slug}`. Its `data` is a `DishPreview` both ways, `draft` false for a published dish. Everyone else gets the 404.
- The site's page passes `noindex={dish.draft}` to the kernel's `<Seo>` and draws `<DraftNote dish={dish} />`, a line that says it's a draft only editors can see, with a link to its editor.
- **Nothing leaks:** for a draft the server answers that address with its ordinary 404, noindex, and no word of the dish, to everyone, so a crawler, a link preview or a visitor learns nothing. Only the signed-in reader's own browser fills the page in.
- The editor links to it, "See it on the site", once the draft is saved. A published dish's unsaved changes have no preview: a save shows at once.

**Server copy** (SPEC 9), what crawlers read at those two addresses without the site writing any:
- `/dishes`: each dish's name, linked, and its tagline; a `CollectionPage` with an `ItemList`.
- `/dishes/<slug>`: the name, tagline, summary, picture, parts with their jobs, versions and allergen line; a `MenuItem`. Never a `Recipe`, which asks for ingredients and steps.
- Neither says anything of nutrition, health, diets or prices.
- The sitemap holds `/dishes`, once a dish is published, and each published dish. A draft is a real 404.
- **A site may write its own words for both.** It lists `/dishes` and `/dishes/:slug` in its `SITE_PAGES`, whose pattern wins over a module's at the same rank (SPEC 9). It starts from `page(db, slug)` or `list_page(db)`, a whole `Page` with the title, description, picture, JSON-LD, dates and `thing`, and swaps in its title and words with `dataclasses.replace`.
- **Then the sitemap is the site's to answer too:** the kernel leaves out a module's entry for an address the site answers, so the site's `sitemap` returns `entries(db)`, and each address is listed once. Without that line the dishes are in neither the sitemap nor `llms.txt`.

**Hooks:** lifecycle, search (name, tagline, summary, parts, versions, allergens), item references (below), server copy, export and erase (the sign-offs a person gave; an erase keeps the dish and its date and drops the name), and the seed (two invented dishes, one published, one draft). It emits `dishes.dish.deleted` and, for each version gone by a save or with its dish, `dishes.version.deleted` (v1 `{id}` each); since 0.1.2 a deleted dish and its versions say so once they leave the trash for good (hook 15, `revisions.md`). No settings, jobs, notices or host variables.

**For other modules** (hook 11, `refs.py`): they store `{type, id}` and ask `kernel.refs`, and neither module requires the other.
- `dishes.dish` ("Dishes"): its title is its name, its line its tagline.
- `dishes.version` ("Dish versions"): its title is "Banana bread: Dairy-free", its line what it changes, its picture and `path` its dish's.
- Both are `live`, with a `path`, only while the dish is published. The path is `/dishes/<slug>` in 0.1.0: read it from the `Ref`, never build it.
- From 0.1.1, both carry the dish's allergen line (`caution`) and when it was last signed off (`changed`, None for a draft), so a module that offers one can show the line with it and ask for another look after a new sign-off (decision 0125; the kernel's `0.1.0-dev.12`).
- The dish page's server copy names its `thing`, `("dishes.dish", id)`, so another module's words can join it (decision 0069).

**Admin screens**, both one column at 390 px with 44 px targets, under the sidebar's Content:
- **`/admin/dishes`, "Dishes":** every dish in order with its picture, name, pill ("Draft" or "Perfected") and home page place; Move up and Move down (and dragging, on a computer); Add a dish, which asks for its name alone.
- **`/admin/dishes/<id>`, the editor:** the words; the picture (From the site, or a photo from the library, with its blink frame); the parts and versions, each added, moved and removed; the colour's swatches; the home page place; the allergen line; Save, with the kit's unsaved-changes guard and save conflict. Then **Sign-off:** what's still missing, and "Mark as perfected", which shows the name and the allergen line once more before it publishes. A published dish says "Perfected by Ana, December 14, 2026", with View on the site and Take it down. Someone without `sign_off` reads a published dish and is told why it can't be edited.

## 3. Data

Branch `dishes`, migration `dishes_0001`.

- **`dishes_dish`:** `id`, `version`, `name`, `slug` (unique, the slug rule), `tagline`, `summary`, `allergens`, `render`, `image_id`, `blink_image_id`, `color`, `home`, `position`, `signed_off_by` (FK `auth_user.id` ON DELETE SET NULL, indexed), `signed_off_at`, `created_at`, `updated_at`, and the lifecycle's three. CHECKs: named; lengths; a render or a photo, never both; a blink only beside a photo; published only when signed off; never scheduled.
- **`dishes_part`** (`dish_id` CASCADE, `position`; `name`, `job`, `render`, `image_id`, `blink_image_id`) keyed by its dish and place, and **`dishes_version`** (`id`; `dish_id` CASCADE and `position`, unique together; `name`, `change`), whose rows a save changes in place.
- Images are media's ids, with no foreign key (SPEC 10), each placed with `media.use` so the library says where it's used and won't delete it.

## 4. Files

`modules/dishes/` whole, decision 0124, the harness's options (its end-to-end server gives dishes the same), its two sample pages and renders (`harness/web/src/dishes.tsx`, `harness/web/public/renders/`), a row for each table in `tests/test_migrations.py`, and the files the tools make again (`catalog.json`, the OpenAPI spec and its types, `docs/HOST-VARIABLES.md`, the event's schema, `package.json`'s `api:*` lines). SPEC and the kernel don't change.

## 5. Out of scope

- `episodes`, a swap picker and nutrition panels: modules of their own, asked for separately. They point at a dish or a version through `kernel.refs`.
- Amounts, methods, nutrition, prices and buying a dish.
- A second draft beside a published dish, moves for a changed address, categories and dietary filters.

## 6. Limits to know

- **Where the site writes its own server copy,** `social` has no link preview for a dish: the kernel makes one only from the module's own page.
- **No limit on renders:** a site names as many as it ships.
- **A person can still type an amount** into a sentence ("200 g of…"): the module has nowhere to keep one, but it doesn't read the words.
- **An owner passes every permission in MechFrame.** To keep sign-off to one person, only they hold the owner role, or the others hold a lesser one. The record names whoever did it either way.
- The allergen line is the site's own words. The module makes sure there is one, not that it's right.

## 7. Acceptance

1. No schema in `openapi.json`, and no column of the three tables, is named for an amount; a body with one is 422.
2. A draft is in no public read, search, sitemap or server copy; signed off, it's in all four, and taken down, in none.
3. Without `sign_off`, signing off is 403 and changing a published dish's words is 403; its order and home page place still save.
4. A sign-off sent with a stale `version` publishes nothing, one read before the dish was taken down among them.
5. The table refuses a published row with no sign-off, whatever code writes it.
6. A render and a photo answer the same shape, each with and without a blink frame.
7. A version keeps its id through a save that renames, changes or moves it.
8. A draft opens on the site's own page for someone with either permission, marked and noindex, and is a 404 with no word of it for everyone else, the server's own answer included.
9. Moving a dish, or changing its home page place, leaves its sign-off's date alone.
10. Both admin pages work at 390 px from the keyboard and pass axe; the server copy passes SPEC 16's public pages row.

## 8. Answers taken, each easy to change before a site counts on it

1. **After a sign-off, only a signer changes what's showing.** Otherwise an edit nobody approved would reach visitors. The other way, a second draft beside the published dish, is a bigger build for later.
2. **Colours, renders and home page places come from the site's code,** not from what's typed on the admin: the site's design holds their looks.
3. **A summary, a picture and an allergen line are needed to publish.** The tagline, parts, versions and colour aren't.
4. **A dish's address is fixed at its first sign-off.**
