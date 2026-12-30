# dishes

The dishes a site is known for: what each one is, its parts and the job each does, its versions and its allergen line. A dish is a private draft until someone trusted with it marks it perfected. It holds no amounts, so a recipe can't leak through it. The site's own code draws the pages. The contract is `dev plans/contracts/dishes.md`; decision 0124 records the module, its two permissions and why it has no amounts.

## What it does

A dish has a name, an address under `/dishes/` (made from the name, editable until its first sign-off, fixed after), a tagline, a summary, up to 12 parts in order (a name, the job it does and a picture of its own), up to 12 versions in order (a name and what it changes), an allergen line, a picture, a color, a place in the order and a place on the home page.

**No amounts.** No column, body or answer holds an amount, a ratio, a temperature, a time or a method, and a body that brings one is refused (422).

**The sign-off.** A draft needs a summary, a picture and an allergen line. Someone holding `dishes.dish.sign_off` marks it as perfected, as they read it: a dish saved, or taken down, since then is refused, and nothing is published. That publishes it, and records who and when. From then on only someone holding both permissions changes what it says, and each such save is their sign-off too, so the record always names who approved what's showing now. Its order and its home page place aren't its content: `manage` alone changes those, and the sign-off's date stays. Either permission takes a dish down, which makes it a draft again, so whoever finds a wrong allergen line can pull the page at once.

**Pictures.** One of the site's own renders (a file shipped in its code, named in its options) or a photo from the media library, see-through ones too. Each may have a second frame of the same size, its `blink`, which the site shows for a moment. Both answer in one shape.

Content › Dishes lists every dish in order, moved with Move up and Move down or dragged. A dish's editor is made for a phone first: one column, every control at least 44 px each way. A save someone else got to first asks which to keep. The editor's History (0.1.2) lists the last 50 saves and brings one back, and a deleted dish waits in Trash for 30 days: both through the kernel's hook 15. Bringing one back onto a dish that's on the site takes both permissions, and it's that person's sign-off, as their save would be.

## Use when / avoid when

- Use when: the site shows the dishes it makes, with what's in each and what each part does.
- Use when: a dish must stay private until one trusted person signs it off.
- Use when: visitors need the allergen line and the versions, and the recipe is a secret.
- Avoid when: visitors should cook it. Amounts, steps and times are a recipe, which this never holds.
- Avoid when: dishes are ordered and paid for; use shop.
- Avoid when: the work is art, design or video; use portfolio.

## What it adds

- **Routes**, under `/api/dishes`:
  - public, published dishes only: `GET /dishes?home=` (all of them in order; `home=true` for those with a home page place) and `GET /dishes/{slug}` (404 `dishes.dish_not_found`);
  - `dishes.dish.manage` or `dishes.dish.sign_off`: `GET /admin/dishes`, `GET /admin/dishes/{id}`, `GET /admin/preview/{slug}`, `GET /admin/choices` and `POST /admin/dishes/{id}/take-down`;
  - `dishes.dish.manage`: `POST /admin/dishes`, `PATCH` and `DELETE /admin/dishes/{id}` and `PUT /admin/order`;
  - `dishes.dish.sign_off`: `POST /admin/dishes/{id}/sign-off`;
  - refusals: 403 `kernel.forbidden` and `dishes.signed_off`; 409 `dishes.changed` (with the dish now), `slug_taken`, `slug_fixed` and `published`; 422 `dishes.not_ready`, `image_not_found`, `blink_size`, `unknown_render`, `unknown_color`, `unknown_home`, `unknown_version`, `order_mismatch` and `too_many`.
- **Tables:** `dishes_dish`, `dishes_part` and `dishes_version` (migration `dishes_0001`, branch `dishes`).
- **Web:** `/admin/dishes` and `/admin/dishes/:id`, under the sidebar's Content. No public page and no header link: the site draws `/dishes` and `/dishes/:slug`.
- **Hooks:** lifecycle and search (`dishes.dish`), item references (`refs.py`: `dishes.dish`, "Dishes", and `dishes.version`, "Dish versions", each with the dish's allergen line and when it was last signed off), server copy (a `CollectionPage` for the list, a `MenuItem` for a dish, never a `Recipe`; the sitemap), export and erase (the sign-offs a person gave; erase keeps the dish and its date and drops the name), versions and the trash (0.1.2, hook 15: `dishes.dish`, every save of what the editor saves, never a sign-off; a deleted dish held for 30 days, its photos with it), and the seed.
- **Events:** emits `dishes.dish.deleted`, once a deleted dish is gone for good, 30 days in the trash later or at Delete forever, and `dishes.version.deleted`, then for each of its versions and at once for one a save takes off (v1 `{id}` each); listens to nothing.
- **Permissions:** `dishes.dish.manage` (admins and editors) and `dishes.dish.sign_off` (no role until an owner gives it to one; owners hold every permission).

## Settings and env vars

None. What a dish may have comes from the site's code (Install notes), and photos are media's.

## Install notes

`mechframe add dishes` (it needs `media`, 0.2.15 or later, since a dish's earlier saves name its pictures with `names`). The migration makes no dish.

1. **Say what a dish may have,** in the site's `backend/app/site/options.py`. Each is optional: with none, dishes work on photos alone, and the editor leaves the color and the home page place out.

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

   A render's file sits in the site's `web/public/`, so its address stays the same from one build to the next. A color is a name the site maps to its own theme token; `swatch` only paints the admin's choice.

2. **Draw the two pages,** `/dishes` and `/dishes/:slug`, as public routes of the site's `defineSite`, from `useDishes()` and `useDish(slug)`. The harness's `harness/web/src/dishes.tsx` is a plain example. A dish's page passes `noindex={dish.draft}` to `<Seo>` and draws `<DraftNote dish={dish} />`: `useDish` gives a draft to people who work on dishes, so they read it on the real page before anyone signs it off. Everyone else gets a 404.

3. **Give the sign-off to one role.** Owners hold every permission, so to keep it to one person, make them the only owner, or give everyone else a lesser role.

4. **Only if the site writes its own server copy** for those addresses (`SITE_PAGES`), start from `page(db, slug)` and `list_page(db)`, and return `entries(db)` from the site's `sitemap`. The kernel leaves out a module's entries for addresses the site answers, so without that line the dishes are in neither the sitemap nor `llms.txt`.

   ```python
   from dataclasses import replace

   from dishes import public as dishes
   from kernel.server_copy import article, h1, p

   found = await dishes.page(db, params["slug"])  # None for a draft: answer None too
   return found and replace(found, title="…", words=article(h1("…"), p("…")))
   ```

## Extension points

- Backend `public.py`: `dish_cards(db, home=False) -> list[DishCard]`, `dish(db, slug) -> LiveDish | None`, `page(db, slug) -> Page | None`, `list_page(db) -> Page` and `entries(db) -> list[Entry]`; the options `Options`, `Render`, `Color` and `Place`; and the types `DishCard`, `LiveDish`, `DishPart`, `DishPicture` and `DishVersion`.
- Web `public.ts`: `useDishes({ home })`, `useDish(slug)`, `DraftNote`, `DISHES`, `dishPath`, and the types `DishCard`, `LiveDish`, `DishPreview`, `DishPart`, `DishPicture` and `DishVersion`.
- `refs.py` gives `dishes.dish` and `dishes.version` to any module that points at things through `kernel.refs`, such as a video of a dish or a nutrition panel for one version. A version keeps its id through every save that renames, changes or moves it, and `dishes.version.deleted` says when it's gone. One that a save took off can come back with the same id, when someone brings back an earlier save of the dish. Read the address from the reference's `path`, never build it.
- The server copy names its thing, `("dishes.dish", id)`, so another module's words can join a dish's page (decision 0069).

## Known limits

- A site holds 200 dishes at most: the lists answer every one, and an order names each.
- A person can still type an amount into a sentence. The module has nowhere to keep one, but it doesn't read the words.
- The module makes sure there is an allergen line, not that it's right.
- A published dish has no second draft beside it: a save by a signer shows at once, and its unsaved changes have no preview. Take the dish down to work on it unseen.
- A dish's address can't change once it's been signed off, and an earlier save brought back after that leaves it as it is.
- Where the site writes its own server copy for a dish, `social` has no link preview for it: the kernel makes one only from the module's own page.
- No categories, dietary filters, prices or nutrition.

## Source and license

New code for MechFrame, on portfolio's and roster's patterns, proprietary (decision 0008).
