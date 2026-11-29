# 0076: roster, a page per member, their work picked through item references, and a member's own permission

- **Date:** 2026-11-29
- **Status:** Decided. The owner approved `dev plans/contracts/roster.md` on 2026-11-29 as recommended, keeping the disciplines as a filter ("approve as recommended but the 'disciplines' will still be used as a filter, I can work that out with the VM Website agent"). Applied with roster 0.1.0.
- **Context:**
  - Vibrant Mindz has seven members, each with a page (`docs/plans/vibrant-mindz-module-plan.md` §2; VM Website's `Collective`, `Artist`, `AdminMembers` and `AdminMember` boards). The module plan says a profile gathers its member's work "from every module", and the AdminMember board draws it as "Gathered automatically, by credit". It's new code, with no source to lift.
  - The kernel's way for that, the profile-tabs hook (hook 10, decision 0052), waits for wave 2b's `profiles`. The credits that exist key by different things: portfolio's and blog's by account, discography's by a name linked to a roster profile (its contract left the link to roster).
  - Decision 0074 found `require_owner_or` lets through anyone holding the permission it names: VM Website's planned seed gives its artist role `roster.profile.manage`, which would open every profile to every artist.
- **Decision:**
  1. **A member's work is picked, through item references** (hook 11, §8, 1). A profile keeps up to 48 `{ref_type, ref_id}` in the member's order (`roster_work`), chosen from any kind a module that's on gives, roster's own left out, live things only. A member's page shows the live ones in tabs, each kind under the settings' `tab_names` (kinds given one name share a tab). Neither the kernel nor any other module changes.
  2. **Two permissions** (§8, 2). `roster.profile.edit` changes the profile linked to your account, only its photo, line, disciplines, bio, links and work, and only while you hold it. `roster.profile.manage` changes everything, adds, orders and deletes profiles, and links each to an account that may edit a profile. Admins and editors hold both; a site's artist role holds `edit` (with `media.image.upload`), never `manage`.
  3. **A profile is hidden until staff show it** (§8, 3). A hidden one has no public page, no search document and no place in the sitemap. `on_ring` says whether the homepage ring shows a shown one; the order is staff's.
  4. **A deleted or erased account** leaves the page as the collective's, without its link (§8, 4).
  5. **Disciplines are the kernel's taxonomy,** `roster_discipline`, any number per profile, a filter on the Collective page (`?discipline=`). The owner keeps them, against the contract's draft, and works out the filter's look with VM Website's session.
  6. **A changed address keeps the old one working** (blog's slug moves), since stage names change.
- **Alternatives:**
  - The profile-tabs hook now (§8, 1). Rejected for now: about five PRs across the kernel, portfolio, blog and discography; a member with no account would show no work; crawlers wouldn't read the tabs; and decision 0052's open question on the hook comes with it.
  - Automatic by credit through an amended hook 11 ("what's credited to this account"). Rejected for now: it amends the kernel and SPEC, and discography's credits name a profile, not an account.
  - One permission, artists editing every profile. Rejected (decision 0074's trap).
  - The disciplines dropped (the contract's draft). Rejected by the owner at approval.
- **Consequences:**
  - roster 0.1.0's tables are `roster_profile`, `roster_work` and `roster_slug_move` (`roster_0001`, depending on `kernel_0014` and `media_0001`). It gives `roster.profile` to `kernel.refs` and search, and `roster_discipline` to taxonomy.
  - Its answer models are named apart from portfolio's and featured's (`MemberDiscipline`, `WorkKind` and the rest): one name in two modules makes the site's OpenAPI rename both.
  - **To follow, outside this decision's PR:** VM Website's seed gives its artist role `roster.profile.edit` and `media.image.upload`, not `roster.profile.manage`, makes the seven members and its `tab_names`, and points its own Collective view and homepage ring at `@/modules/roster/public` (VM Website's session). discography's Credits board links a credit to a member through `roster.profile` (the main lane). Hook 10 waits for wave 2b as decision 0052 has it.
- **See:** `dev plans/contracts/roster.md` §2 and §8; decisions 0052, 0072 and 0074.
