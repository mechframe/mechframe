# Handoff

Overwritten every session. This one: 2026-12-26, Claude Code on the owner's machine, the main lane, M5j: the uploads checked on staging and Stripe connected there, and the side lane's M37 beside it. Corrected 2026-12-27: the order on staging is unproven.

- **Landed in M5j:** the main lane's #310 (payments 0.1.7) and #312 (featured 0.2.8); the side lane's #311 (downloads 0.1.10), #309 (community 0.4.4, comments 0.1.6) and #313 (the kit's search hint).
- **`main`** is 11f2d271 (#313), then documents only: #314 and the PR that corrects this file. The kernel is `0.1.0-dev.11`. Progress: 58 of 62 steps to v1.0 (93%).
- **Open:** nothing but that PR.

## State

- **Step 2b is done.** The owner's uploads passed on staging, on a computer and an iPhone, and VM Website measured the live states. The one fault found: nothing said that what's added to a player isn't saved until Done, then Save and go live. The window now says so at its top (#312).
- **Stripe on staging is connected, and it takes real money** (live mode, the owner's choice, in VM Website's notes). **Checkout and refunds there are unproven.** The owner said an order and its refund both worked (2026-12-26), but VM Website's session found neither at 11:38 pm Eastern: no checkout, refund or accepted Stripe notice in the site's logs since Stripe was connected, Orders empty, and Payments saying no notice yet. Its `docs/HANDOFF.md` has the check; no MechFrame agent has read those records.
  - Only a real refund shows that this key can make one. Whether Connect Stripe's own check would catch a key that can't isn't known: payments' `MODULE.md`, Known limits.
  - The launch uses another Stripe account, which needs its own order and refund: `C:\DEV\VM Website\dev plans\2026-12-24-owner-steps-stripe.md`, section 3.
- **Connect Stripe's window** (#310, PY14 and PY15) names Snapshot, not the Thin that Stripe recommends, and tests that the key can refund.
- **The side lane's M37:** a note has words when the site can't be reached or answers with something that isn't its own (#309; a 404 or 405 from the API itself still has none); the browser asks before a tab closes on Downloads' upload (#311); the search hint is as bright as its magnifier (#313). Its Result: `dev plans/done/2026-12-25-side-lane-m37-empty-note.md`.
- **VM Website:** staging (https://vybesite.com) runs `main` at 11f2d271, #313 included, by its handoff; its health read ok with kernel `dev.11` at 11:28 pm Eastern. The owner switched the site's mail on at 11:15 pm; no message had proven it yet.

## Next

**Main lane** (`dev plans/2026-12-26-next-session-m5k-freeze.md`): the v1.0 freeze, on the owner's word; then what VM Website sends.

**Side lane** (`dev plans/2026-12-26-side-lane-m38-live-words-pillow.md`): "test order" on a site that takes real cards; Pillow 13.1 once it's out; then the owner's pick.

## Open questions for the owner

- **The order on staging:** where was it placed, and which card paid? The site has no record of it. Until one is placed and refunded there, checkout and refunds are unproven. It comes before the site's launch, not the freeze (the owner, 2026-12-07). The steps: `C:\DEV\VM Website\dev plans\2026-12-24-owner-steps-stripe.md`, section 2.
- **The freeze** (decision 0091): SPEC becomes v1.0, and blog, community and payments become `stable`.
  - For: every gap the gate found is closed, and a site can count on the contract. Against: a breaking change to it then needs a new major version, and the launch may still turn one up.
  - Pick: say yes now, and the freeze lands once the gate's rows pass again on today's `main`. The last run is from 2026-12-06, and all three modules have changed since. What staging has found so far was faults, not contract changes.
- **The silent video:** its file has sound. Right-click the site's tab: if it says "Unmute site", Chrome muted the site and nothing needs building.
- **The public bucket's address,** before launch. r2.dev: nothing to do, but Cloudflare limits its rate and says it isn't for production. A custom domain: cached and yours, a DNS step at launch. Pick: the custom domain.
- **`CLAUDE.md`** is 172 lines, over the workspace's 150. Lean it: every session starts cheaper, one session's care to lose nothing. Not now: no risk before the freeze. Pick: right after the freeze.
- **Whether the staging sign-in steps** in this public repo should move to `docs/private/`. Move: less about staging in public. Leave: they hold no key, and git's history keeps them anyway. Pick: leave.
- **A cloud session for one MechFrame job** (asked 2026-12-16): it would work while this PC is off, but the rules in `C:\DEV` would need writing into the repo first. Pick: not before v1.0.

## Notes

- **IDs:**
  - **Main lane:** decisions 0091 (the freeze's) and 0118 to 0120; migrations `kernel_0025`, `shop_0003`, `discography_0005`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`. M5j used none.
  - **Side lane:** decisions 0109 and 0110; migrations `community_0005`, `embeds_0001`, `kernel_0020`, `kernel_0024`. M37 used none.
  - **Kernel builds:** the next is `dev.12`.
- **Pillow** (decision 0116): pip-audit lets CVE-2026-137940 pass until 2027-01-15, with the owner's yes. When 13.1 ships (planned for 2027-01-02; 13.0.0 was the newest on 2026-12-26), raise the floor and remove the entry.
- **Traps met in M5j:**
  - The owner tells whichever session is open. This one wrote test-card steps after the owner had told VM Website's session that Stripe stays in live mode, where test cards are declined. Read that repo's notes, uncommitted ones too, before writing steps for its site.
  - "Both worked" went into these files as said, and the site's own records showed no order. Check a report against the records, through VM Website's session, before writing that a thing works.
  - An address given from memory was wrong. Read each address and button name in the code first.
  - A line that explains a button can be off screen when the button is what's in view: test it at every size (VM Website's UP9).
  - Two or three slow files (`test_auth_contract.py`, `test_site_template.py`, `test_migrations.py`) set a parallel run's time: split them by test id.
- **Still true:** no full local suite before a push; CI's full suite gates landing (25 to 37 minutes). Auto-fix doesn't wake on success: one background `gh pr checks <n> --watch` does. A message to a VM Website session waits until the owner lets it through: tell the owner in the same turn. The first PR to go green lands after telling the other lane; the second merges `main`, runs its set and pushes once.

## Warnings

- **Staging's shop charges real cards.** Never place an order or a refund there, and never press Open it: the owner does.
- Nothing from VybeSite's `dev plans\` or `snapshots\`.
- Never edit `C:\DEV\VM Website`, never type a key for the owner, never create a third-party account, and never apply a site's `railway.ts`. CI's security gates are the owner's to edit.
- No suite calls Stripe or a real OAuth provider: the harness's fakes.
