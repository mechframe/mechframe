# nutrition-facts

A per-serving nutrition panel for anything the site shows, laid out as the US Nutrition Facts label is, with where its numbers came from and a mark on each estimate. The contract is `dev plans/contracts/nutrition-facts.md`; decision 0123 records the module.

## What it does

Staff pick a thing (a dish's version, a product: whatever the modules on offer through the kernel's item references), say what one serving is, name one or two sources, and type each nutrient's amount as they have it. Visitors get those amounts **rounded the way the US label rounds** (21 CFR 101.9), with the % Daily Value from the FDA's current Daily Values. The exact numbers are answered to staff only, since a panel accurate to a tenth of a gram helps someone work a recipe back.

- **A nutrient nobody entered is left out,** never shown as 0. 0 is an amount someone typed.
- **Every number is an estimate until someone says it was measured.** While a food database is a source, every number is one and the mark can't be taken off.
- **It holds facts only.** The serving and the sources are the only words staff type. No field holds a claim ("low in", "good source of"), an ingredient, an amount of one, a yield or a method, and a body with one is refused.
- **When the thing changes later** (its module says when, as `dishes` does from 0.1.1), a live panel is flagged in its editor, in the list and under "Needs you" on the Dashboard. It stays up until someone who may put one live looks: "The numbers are still right", or a save, clears it for the thing as it stood on their screen.
- **Earlier saves and the trash** (0.1.1, the kernel's hook 15): the editor's History lists the last 50 saves and brings one back, on the site only for someone who may put one live, and flagged there for another look, since its numbers were typed for the thing as it was then. A deleted draft waits in Trash for 30 days, and comes back unless what it's for has a new panel.

A panel shows only while its thing does: one for a draft or something deleted is answered to nobody.

## Use when / avoid when

- Use when: the site shows food and wants what's in one serving beside it, in the US Nutrition Facts format.
- Use when: the numbers are worked out elsewhere (a lab, a product's label, a food database) and typed in.
- Use when: each version of a dish or product needs its own numbers.
- Avoid when: the numbers should be worked out from a recipe's ingredients: no field holds one.
- Avoid when: it's the label printed on packaged food, which the law sets the rules for; a panel on a page isn't one.
- Avoid when: the site's visitors expect another country's format (per 100 g, kilojoules, salt).

## What it adds

- **Routes**, under `/api/nutrition-facts`:
  - public: `GET /panels?type=&ids=` (`ids` repeated, 1 to 20): the live panels among those things, in the order asked, each `{about, serving, sources, rows, any_estimated}`; a row's `amount` is ready to print ("12 g", "less than 1 g");
  - either permission: `GET /admin/nutrients`, `GET /admin/panels?type=&q=` (every panel, by what it's for), `GET /admin/panels/{id}` (amounts as typed, and the rows as visitors would see them) and `POST /admin/panels/{id}/unpublish`;
  - `nutrition-facts.panel.manage`: `GET /admin/about?type=&q=&cursor=`, `POST /admin/panels` (`{about}`, 201, an empty draft), `PATCH /admin/panels/{id}` (with `version`; `sources` and `values` sent whole) and `DELETE /admin/panels/{id}` (a draft, into the trash);
  - `nutrition-facts.panel.publish`: `POST /admin/panels/{id}/publish` and `/still-right` (`{version, seen}`, `seen` being the thing's `changed` as it was read);
  - refusals: 409 `nutrition-facts.exists` (with the panel it has), `nutrition-facts.changed` (with the panel as it is now), `nutrition-facts.live` and `nutrition-facts.not_live`; 403 `nutrition-facts.needs_publish`; 422 `nutrition-facts.not_ready` (a field for each thing missing), `nutrition-facts.doesnt_add_up` (both nutrients), `nutrition-facts.unknown_nutrient`, `nutrition-facts.about_not_found`, `nutrition-facts.about_not_allowed`, `nutrition-facts.too_many` and the schema's own.
- **Public pages:** none. A site's page draws a panel ("Extension points", below).
- **The admin pages**, under the sidebar's Content: `/admin/nutrition-facts` (every panel, how it stands, search by name, Add a panel) and `/admin/nutrition-facts/:id`, the editor, with the panel as visitors see it beside the form, the kit's unsaved-changes guard and a save conflict that merges two people's numbers row by row.
- **Table:** `nutrition_facts_panel` (migration `nutrition_facts_0001`, branch `nutrition-facts`).
- **Permissions:** `nutrition-facts.panel.manage` (admin, editor), every draft; `nutrition-facts.panel.publish`, what's on the site, for owners alone until an owner gives it to a role. Either takes a panel down.
- **Hooks:** lifecycle (`nutrition-facts.panel`), item references (what a panel is for), the Dashboard's "Needs you", the site's options, versions and the trash (0.1.1, hook 15: `nutrition-facts.panel`, every save of what the editor saves) and the seed (one live panel, its numbers invented and saying so, for the first live thing it finds).
- **Events, jobs, notifications, search, server copy of its own:** none.

## Settings and env vars

None. A site's code may narrow what a panel is for, in its `app/site/options.py` (hook 12):

```python
from nutrition_facts.public import Options

OPTIONS = {"nutrition-facts": Options(about=("dishes.version",))}
```

Left out, staff choose among everything the modules on offer.

## Install notes

`mechframe add nutrition-facts` (it needs the kernel's `0.1.0-dev.31`, and no other module), then the migrations. Give `nutrition-facts.panel.publish` to a role if someone besides an owner should put panels live.

## Extension points

- **Web, `@/modules/nutrition-facts/public`:** `useNutrition(type, ids)` (the live panels for some things, read once for all of them), `NutritionPanel` (`panel`; `name` when a page draws more than one, `level` for its heading, `className`), and the types `LivePanel`, `PanelRow` and `PanelSource`. A dish's own page:

  ```tsx
  const found = useNutrition("dishes.version", dish.versions.map((each) => each.id));
  return found.data?.items.map((panel) => <NutritionPanel key={panel.about.id} panel={panel} />);
  ```

- **Backend, `nutrition_facts.public`:** `words(db, type, ids)`, the same panels as sections for the page's own server copy; `panels(db, type, ids)`, as the public read answers them; and `Options`.

## Known limits

- The module makes sure a panel says each source's kind and name, not that its numbers are right. No kind is picked for anyone (0.1.4).
- Even rounded, a panel with its serving's weight tells a careful reader something about a recipe, as any label does.
- The rounding and the Daily Values are the FDA's as of December 2026, for adults and children from 4 years. A change to them is an update to the module.
- US format only: no per 100 g, kilojoules, salt or children's Daily Values, and no column for a second serving size.
- Protein has no % Daily Value: the rules ask for it only beside a claim about protein. Omega-3 has none either, and is drawn below the label, since the label may not carry it.
- Nothing goes in the page's JSON-LD: schema.org has no way to say a number is an estimate.
- A thing's module that doesn't say when it changed (`Ref.changed`) never flags a panel.
- A site holds 1,000 panels at most.
- A version is what the editor saves, so bringing one back never puts a panel up or takes it down.

## Source and license

New code for MechFrame, proprietary (decision 0008). The rounding rules and Daily Values are facts from 21 CFR 101.9 and the FDA's labeling guidance.
