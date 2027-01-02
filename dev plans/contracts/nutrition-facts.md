---
feature: The nutrition-facts module, a per-serving panel for any thing on the site (a dish's version, a product), with where its numbers came from and an estimate mark on each value. Facts only, with no field for a claim
status: approved
approved: 2026-12-29, the owner, with its merge ("Yes, merge when checks pass"), on the recommended answers in §8
plan: asked for by the owner for a food site built on MechFrame (2026-12-29); not on `docs/plans/module-roadmap.md` before this
changed: 2026-12-29, on the asking project's review: up to two sources, omega-3, and a flag when the dish changes later; then as built: a row's `section`, `values` sent as a map, the admin's list whole
pr: one, nutrition-facts 0.1.0, after the kernel's `Ref` fields (`swap-picker`'s contract, §2; decision 0125); its number read from GitHub after the push; decision 0123; migration `nutrition_facts_0001`
---

# Contract: `nutrition-facts`

## 1. Goal

A page shows what's in one serving, laid out the way people know from US packaging, and is honest about it: every panel names its source, and every value that wasn't measured says it's an estimate. A value nobody entered is left out, never shown as zero.

**What it never holds:** ingredients, amounts of them, a yield or a method. So it can't work the numbers out from a recipe: that's done elsewhere and the results are typed in. No table has a column for one, and an unknown field is refused (422).

**Next to `dishes`:** the module points at a dish's version through `kernel.refs` and neither requires the other. The roadmap's `recipes` could show its panels the same way.

## 2. Interfaces

### nutrition-facts 0.1.0 (requires the kernel `^0.1.0-dev.12`; decision 0123)

**A panel** (content type `nutrition-facts.panel`), one for each thing:

| Field | What it holds |
|---|---|
| `about` | the thing, `{type, id}` as `kernel.refs` names it: `dishes.version`, `dishes.dish`, `shop.product` |
| `serving` | 1 to 80 characters: "1 slice (45 g)" |
| `sources` | one or two, each with its `kind`, `lab` (a lab's analysis), `label` (a product's label) or `database` (a food database); its `name`, up to 200 ("USDA FoodData Central"); and optionally an https `url` and the `date` the numbers were taken |
| `values` | for each nutrient entered, its amount and whether it's an estimate |
| lifecycle | draft or published, and `version` |

**The nutrients** are a fixed list in the US label's order and units: Calories; Total Fat, Saturated Fat, Trans Fat; Cholesterol; Sodium; Total Carbohydrate, Dietary Fiber, Total Sugars, Added Sugars; Protein; Vitamin D, Calcium, Iron, Potassium; then the ones a label may add (the other fats and fibres, sugar alcohol, and the other vitamins and minerals with a Daily Value). **Omega-3** comes last, in milligrams with no % Daily Value, under a rule of its own: the US rules let nothing outside their list into the label itself, so the panel draws it just below.

**Estimates:** a new value starts marked as one, and staff take the mark off a value that was measured. Once either source is a `database`, every value is an estimate and the mark can't be taken off: a panel that mixes a database with product labels can't say which numbers came from where.

**What visitors get is rounded** by the US label's rules (21 CFR 101.9): calories to the nearest 5 or 10, fat to the half gram under 5 g, sodium to 5 or 10 mg, and so on, with the % Daily Value from the FDA's current Daily Values. The exact numbers typed in are answered to staff only: a panel accurate to a tenth of a gram helps someone work a recipe back.

**When the dish changes later,** a live panel is flagged as `swap-picker`'s pickers are: on its row, in its editor and under "Needs you". It stays up, and "The numbers are still right" or a save clears it. It needs the dish's `changed`, which `dishes` gives from 0.1.1.

**Facts only:** the serving and the sources are the only words staff type. There's no field for "low in" or "good source of", and the module writes none.

**Permissions**, as `dishes` splits them:
- `nutrition-facts.panel.manage`: "Edit draft nutrition panels, and take one down" (admin, editor).
- `nutrition-facts.panel.publish`: "Put a nutrition panel live, and change one that's live" (no role by default: owners alone, until an owner gives it to a role).

**To go live** a panel needs its serving, a source with its kind and name, and Calories; otherwise 422 `nutrition-facts.not_ready`, naming what's missing. Neither can one whose thing was deleted. A part can't be more than its whole (saturated and trans fat within total fat; fibre and sugars each within carbohydrate; added sugars within total): 422 `nutrition-facts.doesnt_add_up`, naming both.

**HTTP** (`/api/nutrition-facts`):
- `GET /panels?type=&ids=` (public, 1 to 20 ids) → `{items: [LivePanel]}`: the live panels among those things, and only for things the site shows now. A dish's page asks once for all its versions.
  - `LivePanel` is `{about: {type, id}, serving, sources: [{kind, words, name, url, date}], rows: [{key, name, amount, percent, estimated, level, section}], any_estimated}`: `amount` is ready to print ("12 g", "less than 1 g"), `percent` a whole number or null, `level` how far the row is set in, and `section` where it goes: `main`, `vitamins`, or `below` the label itself.
- `GET /admin/nutrients` → the list, each with its unit.
- `GET /admin/panels?type=&q=` → every panel, by what it's for: its name and `state` (`live`, `hidden` or `gone`), `status`, `missing`, `needs_look` (it changed since someone last said the numbers are right) and `version`. No pages: a site holds 1,000 at most.
- `GET /admin/panels/{id}` → `AdminPanel`: the same, with every field exactly as typed, and `rows`, as visitors would see them.
- `POST /admin/panels` (`manage`) `{about}` → 201, a draft; 409 `nutrition-facts.exists` when the thing has one.
- `PATCH /admin/panels/{id}` (`manage`; and `publish` for a live one) `{version, serving?, sources?, values?, seen?}`, `sources` and `values` (`{total_fat: {amount, estimated}}`) sent whole; `POST …/publish` and `POST …/still-right` (`publish`) `{version, seen}`; `POST …/unpublish` (either); `DELETE …` (`manage`), for a draft. Going live and being taken down each move `version`, so an old publish can't put back a panel that was taken down, and numbers typed on a draft someone put live meanwhile are never saved onto the site unseen.
- `GET /admin/about?type=&q=&cursor=` → things to add a panel for, each saying whether it has one.

**What the site's code gives it** (hook 12), optional: `Options(about=("dishes.version",))`, the types a panel may be for.

**For the site's pages:**
- **Web**, `@/modules/nutrition-facts/public`: `useNutrition(type, ids)` and `<NutritionPanel panel />`: a real table in the theme's tokens, "est." beside each estimated value, what the mark means, each source, and the % Daily Value note.
- **Backend**, `nutrition_facts.public`: `words(db, type, ids)`, the same panel for the page's server copy; and `Options`.

**Hooks:** lifecycle, item references (what a panel is for), the Dashboard's "Needs you" and the seed. No public pages, search, settings, events, jobs or host variables, and nothing about a person.

**Admin screens**, one column at 390 px, under Content: **`/admin/nutrition-facts`** lists the panels by what they're for, with a pill (Draft, Live, or Check the numbers) and what each still needs; Add a panel picks the thing. **`/admin/nutrition-facts/<id>`** is the editor: the serving, the sources, the label's 15 values with their units and an Estimate box each, "More nutrients" closed below; the panel as visitors see it beside them, and "Put it on the site". Since 0.1.1, History brings an earlier save back and Delete goes to Trash for 30 days (hook 15, `revisions.md`).

## 3. Data

Branch `nutrition-facts`, migration `nutrition_facts_0001`: one table, `nutrition_facts_panel` (`id`, `about_type` and `about_id` unique together, `about_seen`, `serving`, `sources` and `amounts` as JSONB, the second keyed by nutrient, the lifecycle's three, `version`, `created_at`, `updated_at`).

## 4. Files

`modules/nutrition-facts/` whole, decision 0123, the harness's options and the generated files. The kernel's two `Ref` fields come first, in their own PR.

## 5. Out of scope

- Working values out from ingredients, or looking them up in a food database.
- Labels for packaged food: a panel on a website isn't one, and whoever sells packaged food needs a label made to the rules.
- Other countries' formats (per 100 g, kilojoules, salt), children's Daily Values, and health or nutrient claims.
- Nutrition in the page's JSON-LD: schema.org has no way to say a value is an estimate.

## 6. Limits to know

- The module makes sure a panel names its source, not that the numbers are right. Since 0.1.4 a new source has no kind picked for it: a draft's may say none yet.
- Even rounded, a panel with its serving's weight tells a careful reader something about a recipe, as any label does.
- The Daily Values and the rounding are the FDA's as of 2026-12; a change to them is an update to the module.

## 7. Acceptance

1. No schema in `openapi.json`, and no column, is named for an ingredient or its amount; a body with one is 422.
2. A public answer never holds an unrounded number; each rounding rule and Daily Value is tested against the regulation's own edges.
3. A value nobody entered appears nowhere in public, and never as 0.
4. With a `database` among the sources every value is marked, whatever the body says.
5. A panel for a draft or deleted thing is answered to nobody.
6. Without `publish`, putting one live or changing a live one is 403; a stale `version` publishes nothing.
7. The panel reads correctly as a table to a screen reader, at 390 px, and passes axe.
8. A live panel whose dish has changed since is flagged, stays public, and is clear again once approved.
9. The module works, and its tests pass, with no `dishes` installed.

## 8. Answers taken, each easy to change before a site counts on it

1. **The US label's format, rounding and Daily Values.** Staff choose which nutrients show, panel by panel: one left empty isn't there. The rounding is fixed in 0.1.0, since exact numbers help someone work a recipe back; a setting for it is a small change if the owner wants one.
2. **% Daily Value is shown.** Protein has none, since the rules ask for it only beside a protein claim.
3. **Rounded in public, exact on the admin.** The other way is to print what's typed.
4. **One panel for each thing.** A second serving size would be a second panel, later.
