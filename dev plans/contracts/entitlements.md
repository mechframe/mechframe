---
feature: Hook 9, entitlements: one lock a module puts on a thing, opened by whichever module sold or granted it
status: approved
approved: 2026-12-02 (the owner, "Approved", with the three answers in §8 as recommended)
plan: decision 0052 (item 11, the order); dev plans/contracts/hooks.md §2 row 9, which this makes exact; docs/plans/vibrant-mindz-module-plan.md §5 (downloads); skills/mechframe-hook-designer/SKILL.md
pr: one PR, the next number from GitHub just before the push (the kernel, the probe, the tests, SPEC and the records together)
---

# Contract: entitlements (hook 9)

## 1. Goal

A module can lock a thing (a paid file, a member-only video, a paid channel) without importing the module that sells or grants the way in. Any module that can open it (`downloads` and its purchases at step 5, `memberships`, `ai-studio` later) says so the same way, so a site holds any mix of them and none of them knows another. Step 5's `downloads` is the first to fill it, and community's paid channels (M20's contracts, approved 2026-12-02) wait for it.

## 2. Interfaces

Optional, like every hook: a module that neither locks nor opens anything declares nothing, and a kind nobody opens is denied.

**A module that can open a kind** gives `entitlements.py`'s `GRANTS`, a tuple of `entitlements.Source` (one per kind, as `SEARCH` and `REFS` are), and lists the kinds in `module.json`'s `grants: ["downloads.file"]`. A kind is `<module id>.<name>` of the thing locked, which may be another module's (`memberships` opens `media.video`). The start refuses a source whose kind the manifest doesn't list, and a listed kind with no source.

```python
class PaidFiles(entitlements.Source):
    kind = "downloads.file"
    async def grant(self, db, subject: entitlements.Subject, resource_id: str) -> entitlements.Grant | None: ...
    async def offers(self, db, resource_id: str) -> list[entitlements.Offer]: return []   # the default
GRANTS = (PaidFiles(),)
```

- `entitlements.Subject(user_id: UUID | None, email: str | None)`. For a signed-in person, `email` is their address only once it's confirmed, since a guest's purchase kept by address must not open for whoever registers that address first. A module holding an address it has proved another way (a signed emailed link) may ask with `Subject(None, address)`: the caller vouches for it.
- `entitlements.Grant(reason: str, until: datetime | None = None)`: `reason` is for logs, `until` for a module that wants it.
- `entitlements.Offer(label: str, link: str)`: how to get in, "Join Gold", a path on the site.

**A module that locks a thing** (any module, in its own routes):

- `kernel.require_access(kind: str, *, param: str = "id", permission: str | None = None)`, a route dependency giving the `entitlements.Grant`. 401 `kernel.not_signed_in` signed out; 403 `kernel.no_access` unless a source on grants it. **Owners pass** (reason `owner`), and so does anyone holding `permission` when given, so an editor previews what they manage. The route audit counts it as an access mark (`entitlement`).
- **The same question in code**, for a list or a socket, which have no route dependency (community's channel list and its socket, M20): `await entitlements.check(db, kind, resource_id, subject, *, permission=None) -> Grant | None`, with the same owner and `permission` passes; `await entitlements.granted(db, user, kind, resource_ids, *, permission=None) -> set[str]`, which of these ids the person may open; and `entitlements.subject_of(user) -> Subject`, the account's id and its address only if confirmed. The modules that are on are asked in id order, the first grant wins, and a source that raises is no grant (logged by its error's type, never its message). Deny by default.
- **A grant is a check, never a spend.** A module that counts uses (a download's "3 left") spends in its own transaction and checks there again.

**HTTP**, one route: `GET /api/kernel/access?kind=&id=` (public, `rate_limit("60/1m")`) answers `{granted: bool, offers: [{module, label, link}]}`; signed out, `granted` is false and the offers still show, so a locked thing can say how to get it; `offers` is empty once granted. 422 `kernel.invalid_request` for a `kind` that isn't `<id>.<name>` or an `id` over 200 characters. A link that isn't a path on the site is dropped and logged.

**Web:** `useAccess(kind, id)` in the kernel's web (exported beside `useConsent`) gives `{granted, offers, loading}`, `granted` false while it loads, asked again when the person signs in or out. It only decides what to draw; the server checks every time (SPEC 14.8).

## 3. Data

None: no kernel table, no migration and no permission. A grant lives in the granting module's own tables (purchases, subscriptions). Entitlements aren't 14.8's permissions: no role, override or Roles page.

## 4. Files

`kernel/backend/kernel/entitlements.py` (new); `require_access` in `kernel/auth/dependencies.py` and the route in `kernel/routes.py`; `kernel/__init__.py`; `InstalledModule.entitlements` and its discovery in `kernel/modules.py` (`_attribute`), with the start's two refusals; `schema/module.schema.json` and `tools/validate_schemas.py` (`grants`); `kernel/web/src/access/access.tsx` and `kernel/web/index.ts`; `modules/_template` (`grants: []`, an empty `entitlements.py`, a line under "Extension points"); `harness/probe.py` (a source for `probe.thing` and a locked route; `probe-addon` none); SPEC 5, 6, 7 (the file and the hooks index's tenth row), 8; the `module-contract-lint` and `mechframe-module-extractor` rows; `docs/SKILL-BACKLOG.md`; decision 0052's Status and item 12; this contract's note in `hooks.md`.

## 5. Conventions this follows

`skills/mechframe-hook-designer/SKILL.md`; `kernel/backend/kernel/refs.py` and `search.py` (a `Source` per kind, only the modules that are on asked); `privacy.py` (`data_hooks` against the file, `Subject`); hook 8's savepoints, so one source's database error leaves the request's transaction readable; SPEC 14.8 (deny by default, the server checks every time).

## 6. Non-goals

- No table of grants, no admin page for them: whoever sells keeps its own records.
- No spending or counting (§2), no audit entry per check, no caching.
- No `gates` field: the kernel can't know which module locks which kind until its route runs. `grants` shows an agent what can be opened.
- No payment, membership or download here; they're step 5 and wave 2a.
- No profile tabs (hook 10).

## 7. Acceptance

Tests seen failing first; `kernel/tests/test_entitlements.py`, the schema test, a discovery test through `harness/registry.py`, and `kernel/tests/contract/test_hook_entitlements.py` (HTTP only, on `probe` and `probe-addon`):

1. A locked probe route is 403 `kernel.no_access` until the probe's source grants (a row for the person), then 200; signed out is 401.
2. A grant by address opens only for a confirmed address: the same row never opens for an unconfirmed one.
3. `GET /api/kernel/access`: `granted` and `offers` for `probe.thing`, nothing from `probe-addon`; offers empty once granted; 422 for a bad kind; an offer's off-site link is dropped.
4. An owner passes with no grant; a holder of `permission` passes; a member without it doesn't. `granted` answers only the ids the person may open, and `subject_of` leaves an unconfirmed address out.
5. A source that raises is no grant and the next source still answers; the module's switch off takes its grants away.
6. The start refuses a source whose kind the manifest lacks, and a kind with no source.
7. Vitest: `useAccess` is false while loading and after a sign out, true once granted.
8. **A mutant** (the first-grant return removed, and the owner pass removed) fails a test, named in the PR.

Then lint, types, `module-contract-lint` on `modules/_template`, the targeted set (CI's full suite gates landing). **Done when** the tenth row is in SPEC 7's index and decision 0052's Status reads "1 to 9 and 11 to 12 applied".

## 8. Open questions

For the owner, each with my answer:

1. **Owners and staff:** owners pass every lock, and other staff only through the permission the locking module names. Yes, or should staff never pass?
2. **Addresses:** a guest's purchase kept by address opens for an account only once its address is confirmed. Yes? It means a new buyer confirms their email to see old guest downloads.
3. **Locked things' offers:** shown to anyone who asks, signed out included, so a visitor sees "Join Gold". Any lock that must not say it exists?

## Changes after approval

None yet. On approval, `hooks.md` row 9 gets a note: the source is a tuple of `Source` (not a dict of functions) and takes a `Subject`, so offers and addresses fit.
