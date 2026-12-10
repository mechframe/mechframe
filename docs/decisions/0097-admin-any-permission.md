# 0097: An admin page any one of several permissions opens: `permission: { anyOf }`

- **Date:** 2026-12-10
- **Status:** Decided; applied with its PR. The owner approved `dev plans/contracts/admin-any-permission.md` on 2026-12-10 ("Approve both"), as recommended: `{ anyOf: [...] }` in the object shape.
- **Context:**
  - An admin route and its sidebar link each named one permission. Marketplace › Downloads holds Purchases and Rules (`downloads.access.manage`) and Private files (`downloads.file.manage`), so it asked `downloads.file.manage`, and a role holding only `downloads.access.manage` got the no-access page. It reached its purchases only through the API (decision 0088, item 12; #221's review).
  - The page already drew each card for its own permission, so only the door was wrong.
- **Decision:**
  1. **The type:** `Permission = string | { anyOf: readonly string[] }`, with `holds(can, permission)`, both exported from `@/kernel` (`kernel/web/src/session/permission.ts`). None given passes; a key passes its holder; an `anyOf` passes a holder of any of its keys.
  2. **Where it's taken:** `ModuleRoute.permission` and every link slot's `LinkEntry.permission`, so `nav.admin`'s entries too; `RequirePermission` takes one. `useSlot`'s filter and `RequirePermission` go through `holds`.
  3. **What's refused:** the start refuses a route's or a fixed link's `anyOf` with fewer than two keys, a key twice, or a key that isn't a non-empty string, naming the module and the path; a link loaded from a module's API with such a permission is left out with the console's warning, as one off the site is.
  4. **The rule (SPEC section 8):** a page that names `anyOf` MUST draw each section, and each control, only for the holders of the permission its routes ask. Opening the page grants nothing: every API route keeps its own access.
  5. **Unchanged:** the part slots (`admin.dashboard.widget`, `admin.settings.section`, `editor.tools`, `content.share`, `shop.order.actions`, `refs.upload`) keep one key, since a part is one action; the kernel's own pages keep one key each; nothing on the server changes.
  6. **downloads 0.1.4:** its route and its `nav.admin` link take `{ anyOf: [MANAGE_FILES, MANAGE_ACCESS] }`, and its Known limit goes. For someone holding both, the page draws as before, so VM Website's board measure stands.
- **Alternatives:**
  - An array, `permission: [a, b]`. Not taken: whether a list means any or all is a guess; `anyOf` says it.
  - Splitting Downloads into two pages. Not taken: VM Website's board draws one page, and other modules would meet the same gap.
  - `allOf` or nesting. Not taken: no page needs them.
  - Leaving the route on one key and giving the access-only role `downloads.file.manage` too. Not taken: it grants deleting files to someone who only resends links.
- **Consequences:**
  - A module can move a page to `anyOf` in a patch of its own when a site's custom role needs it; media and campaigns stay on one key, since their default roles hold all their permissions.
  - Code that read `entry.permission` as a string must allow the object: in this repo only the kernel's `useSlot` and `RequirePermission` read it, and both go through `holds`.
  - `skills/module-contract-lint` names the rule; the owner's account copy of the skill waits for the next skill batch (`docs/SKILL-BACKLOG.md`).
- **See:** `dev plans/contracts/admin-any-permission.md`; decisions 0042, 0044 and 0088.
