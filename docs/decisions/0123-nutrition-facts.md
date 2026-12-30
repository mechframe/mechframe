# 0123: nutrition-facts, a panel typed in, rounded for visitors, and no recipe in it

- **Date:** 2026-12-29
- **Status:** Decided. The owner asked for the module on 2026-12-29; it's built on the contract's recommended answers (`dev plans/contracts/nutrition-facts.md` §8), and merged on the owner's yes the same day (#326). Applied with nutrition-facts 0.1.0, after the kernel's `0.1.0-dev.12` (decision 0125).
- **Context:**
  - A site that shows food wants what's in one serving beside it, in the format people know from US packaging, for each version of a dish.
  - The recipe behind it may be private. A module that worked the numbers out would have to hold the ingredients and their amounts, and a panel exact to a tenth of a gram helps someone work them back.
  - Most of the numbers are estimates from a food database, and a page that doesn't say so misleads.
- **Decision:**
  1. **The numbers are typed in, never worked out.** No table, field or answer is named for an ingredient, an amount of one, a yield or a method, and an unknown field is a 422.
  2. **Visitors get rounded amounts only,** by 21 CFR 101.9's rules, with the FDA's Daily Values; the amounts as typed are answered to staff alone. The rounding is in the server, so no public answer holds an exact number.
  3. **An estimate is the default.** Staff take the mark off a number that was measured, and can't while a food database is a source.
  4. **A nutrient nobody entered is left out,** and a part more than its whole is refused.
  5. **One panel for each thing, by item reference** (hook 11), so the module requires none that shows things. It's a pointer, not a use: deleting the thing isn't held, and its panel stops showing.
  6. **Two permissions,** as `dishes` splits them: drafts for admins and editors, what's on the site for owners alone until they give it to a role.
  7. **A live panel is flagged, not taken down, when its thing changes** (`Ref.changed`, decision 0125). `about_seen` keeps the thing's time as it stood on the screen of whoever last said the numbers were right, so a change made while they were reading flags it again.
  8. **Omega-3 is drawn below the label:** 101.9 lets nothing outside its own list into the label.
- **Alternatives:**
  - **Working the numbers out from a recipe.** Rejected: it needs the recipe.
  - **Printing the numbers as typed.** Rejected: see 2. A site's own setting for it can come later.
  - **A panel per dish, with a column for each version.** Rejected: a version is a thing of its own, and each has its own row.
  - **Hiding a panel once its thing changes.** Rejected: a changed word on a dish would empty its page. Whoever answers for the numbers decides.
  - **Nutrition in the JSON-LD.** Rejected: schema.org can't say a number is an estimate.
- **Consequences:**
  - A change to the FDA's rounding or Daily Values is an update to the module.
  - A module whose things change in ways that matter gives `Ref.changed`; one that doesn't never flags.
- **See:** `modules/nutrition-facts/MODULE.md`; decisions 0072, 0081, 0082, 0124 and 0125.
