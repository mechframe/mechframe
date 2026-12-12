---
feature: An admin page any one of several permissions opens: `permission: { anyOf }` on admin routes and links (decision 0097)
status: approved
approved: 2026-12-10, the owner ("Approve both", as recommended)
plan: `dev plans/done/2026-12-08-side-lane-m28-community-then-221.md`, job 2 (#221's second kernel contract)
pr: — (read from GitHub just before the push)
---

# Contract: an admin page for any of its permissions

## 1. Goal

A page that holds sections for different permissions opens for anyone who holds one of them, and shows each person only their own sections. Today an admin route and its sidebar link each name one permission. So Marketplace › Downloads asks `downloads.file.manage`, and a role holding only `downloads.access.manage` gets the no-access page. That role reaches its purchases only through the API (decision 0088, item 12). After this change, that role follows Marketplace › Downloads from the sidebar and sees Purchases and Rules, but not Files or Add a file.

## 2. Interfaces

- **The type and the check** (new, `kernel/web/src/session/permission.ts`, exported from `@/kernel`):
  ```ts
  /** One permission's key, or any one of several: a page whose sections each need their own (decision 0097). */
  export type Permission = string | { anyOf: readonly string[] };
  /** Whether someone who holds the keys `can` answers true for passes `permission`; none given passes. */
  export function holds(can: (key: string) => boolean, permission: Permission | undefined): boolean;
  ```
- **Where it's taken:** `ModuleRoute.permission?: Permission`. An admin route still MUST name one. `LinkEntry.permission?: Permission`, for all four link slots, so `nav.admin`'s entries too. `RequirePermission({ permission: Permission })`.
- **Where it's read:** `useSlot`'s filter and `RequirePermission` go through `holds`.
- **Refused at the start** (`defineModule`'s checks, for routes and for a module's fixed links):
  - an `anyOf` with fewer than two keys, a key twice, or a key that isn't a non-empty string. The error names the module and the path, as the other route checks do.
  - A link loaded from a module's API whose `permission` isn't a key or such an `anyOf` is left out with the console's warning, as a link off the site is.
- **Unchanged:**
  - The part slots (`admin.dashboard.widget`, `admin.settings.section`, `editor.tools`, `content.share`, `shop.order.actions`, `refs.upload`) keep one key: a part is one action.
  - The kernel's own pages keep one key each.
  - The backend: every API route keeps its own access (SPEC section 7), so opening a page grants nothing.
- **The rule (SPEC section 8):** a page that names `anyOf` MUST draw each section, and each control, only for the holders of the permission its routes ask.
- **downloads' patch:** the route and the `nav.admin` link take `permission: { anyOf: [MANAGE_FILES, MANAGE_ACCESS] }`. `AdminDownloads` already draws Purchases and Rules for `can(MANAGE_ACCESS)`, and Files and Add a file for `can(MANAGE_FILES)`. For someone who holds both, the page draws exactly as today, so VM Website's board measure stands.

## 3. Data

None.

## 4. Files

- **The kernel's web:**
  - `kernel/web/src/session/permission.ts` (new) and `permission.test.ts`.
  - `modules.ts`: the type and the start's check.
  - `guards/guards.tsx`: `RequirePermission`.
  - `app/routes.tsx`.
  - `slots/types.ts` (`LinkEntry`), `slots/slots.tsx` (`may` and the loaded links' check).
  - The `@/kernel` exports.
  - The tests beside each.
- **downloads' next patch** (0.1.3, or 0.1.4 if the refs contract lands first):
  - `web/module.web.ts`;
  - the page's test, `tests/web/downloads.test.tsx`;
  - `MODULE.md`'s permissions;
  - `CHANGELOG.md`, the version, and the generated files made again (`openapi.json`'s version, `catalog.json`, `docs/HOST-VARIABLES.md`).
- **The record:**
  - `SPEC.md`: section 6's web surface gains `Permission` and `holds`; section 8 gains the shell's admin pages, the typed slots' links and the rule; the change log.
  - `docs/decisions/0097-admin-any-permission.md`, with its README row; `docs/progress.json`, rows only.
  - `skills/module-contract-lint/SKILL.md`'s line on admin routes: one key, or an `anyOf` of two or more.

## 5. Conventions this follows

- `CLAUDE.md`'s Rules: tests first, one PR, the spec as the contract.
- `kernel/web/src/modules.ts`'s start checks (an error naming the module and the path).
- `slots.tsx`'s `fits` (a loaded link that doesn't fit is left out, with a warning).
- `AdminDownloads`'s per-section `can`, the pattern a page naming `anyOf` follows.

## 6. Non-goals

- `allOf`, or any other combination: no page needs one.
- Moving media's or campaigns' pages to `anyOf`. Their default roles hold all their permissions, so no default role meets the gap. Each can adopt it in its own patch when a site's custom role needs it.
- Splitting Downloads into two pages.
- Any change to roles, permissions or `require_access`.

## 7. Acceptance

- **Vitest, each seen failing first:**
  - `permission.test.ts`:
    - a key held passes and one not held fails;
    - an `anyOf` passes for a holder of its first key or its second, and fails for neither;
    - none given passes.
  - `modules.test.ts`:
    - an admin route with `{ anyOf: [a, b] }` is taken;
    - `[]`, `[a]`, `[a, a]` and `[""]` are each refused, the error naming the module and the path;
    - so are the same in a fixed `nav.admin` link.
  - `routes.test.tsx`: such an admin route opens for a holder of its second key alone, and draws the no-access page for neither.
  - `slots.test.tsx`:
    - such a `nav.admin` entry shows for either key and is hidden for neither;
    - a loaded link with `{ anyOf: "x" }` is left out, with the warning.
  - downloads' page test:
    - someone with only `downloads.access.manage` sees Purchases and Rules, and no Files or Add a file;
    - someone with only `downloads.file.manage` sees the reverse.
- **The targeted set:** downloads' tests, `tests/`, `kernel/tests/contract/`, lint, typecheck and Vitest. Then downloads' e2e specs, both themes, as today.

## 8. Open questions

Answered by the owner, 2026-12-10 ("Approve both"), as recommended: (A) `permission: { anyOf }` on admin routes and links, in the object's shape. The options as they were put:

1. **How should a page open for either permission?**
   - **(A) `permission: { anyOf }` on admin routes and links, as written. Recommended.**
     - Pros: one small kernel change. The page and the board stay one page. The next hub page, such as media's images and videos for a custom role, needs nothing new.
     - Cons: the page must hide what each person can't use. A page that forgets shows controls that answer 403. The rule and a page test per adopter cover that.
   - **(B) Split Downloads into two pages** (Files; Purchases and Rules), each with one permission.
     - Pros: no kernel change.
     - Cons: VM Website's board is one page with three cards, so the board and its measure change. There are two sidebar links where there was one, and every later hub page has to split too.
   - **(C) Keep it as it is** (decision 0088's note).
     - Pros: nothing to do. Only a custom role meets the gap, since an admin holds both.
     - Cons: a "Downloads support" role still can't open its own page.
2. **The shape:** `{ anyOf: [...] }` (recommended) or a bare array.
   - The object says what it means. A bare array is shorter, but reads as "all of" just as easily, and the agents copying modules will read it.

## Changes after approval

- **2026-12-10, in the build:** the start checks a public or member route's permission too, when it names one, as it does an admin route's: none is read, but a bad one is a mistake all the same. `isPermission`, the shape check, stays inside the kernel beside `holds`; only `Permission` and `holds` are exported. downloads' patch is 0.1.4, since the refs contract (decision 0092, #240) took 0.1.3. Contract change: none.
