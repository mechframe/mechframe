# Handoff

Overwritten every session. This one: 2026-12-26 to 2026-12-29, Claude Code on the owner's machine, the main lane, M5k: the v1.0 freeze landed and the beat store's backend built, with the side lane's M38 beside it. The owner asked both lanes to finish and hand off.

- **Landed:** #317 (the freeze: SPEC is v1.0; blog, community and payments are `stable`; decision 0091) and the side lane's #318 (payments 0.1.9, shop 0.1.10).
- **Open when this was written:** #319 (licensing 0.1.0, decision 0118, with this file) and the side lane's #320 (payments 0.1.10). Each waited for CI and reviews.
- **`main`** was 13bfc460 (#318). The kernel is `0.1.0-dev.11`. Progress: 58 of 62 steps to v1.0 (93%); licensing is step 6, after v1.0.

## State

- **Licensing, the beat store,** is being built now without holding the launch (the owner, 2026-12-27), to `dev plans/contracts/licensing.md` (approved 2026-12-28): Basic $49.99 (WAV), Premium $99.99 (WAV and stems), Exclusive from $499 (every file), with no limit on use.
  - **0.1.0 is the backend alone.** 92 tests, 97% of its lines. The first review found real faults (a renamed beat, a download as a refund lands, names the PDF can't print): each fixed, with a test.
  - **Nothing can sell yet:** both agreements hold `[LAWYER: …]` marks, and the system won't use them. Even finished, don't make one active on a public site before 0.1.2: the links it mails have no pages.
- **The side lane's M38:** the words on Payments and Products follow the Stripe key, so a live one says an order charges a real card (#318). #320 is the same for Roles, and VM Website measured it right.
- **VM Website:** staging (https://vybesite.com) runs `main` at 11f2d271, none of #318 to #320; its health read ok on 2026-12-29. Its mail works, and Stripe is live there. **No order has been placed.**

## Next

**Main lane** (`dev plans/2026-12-29-next-session-m5l-licensing-admin.md`): land #319, then licensing's staff pages (0.1.1), then the public ones (0.1.2).

**Side lane** (`dev plans/2026-12-29-side-lane-m39-pillow.md`): land #320, Pillow 13.1 once it's out, then the owner's pick.

**The owner:**
- a lawyer to write the two agreements;
- a real order on staging and its refund, before the launch (`C:\DEV\VM Website\dev plans\2026-12-24-owner-steps-stripe.md`, section 2).

## Open questions for the owner

- **For the lawyer to confirm** (assumed in the build): licenses have no end date; the writing is split 50/50 between the buyer and the beat's makers; film, TV, ads and games go through the request form, whichever license someone has.
- **The silent video:** its file has sound. Right-click the site's tab: if it says "Unmute site", Chrome muted the site and nothing needs building.
- **The public bucket's address,** before launch. r2.dev: nothing to do, but Cloudflare limits its rate and says it isn't for production. A custom domain: cached and yours, a DNS step at launch. Pick: the custom domain.
- **`CLAUDE.md`** is over the workspace's 150 lines. Lean it: every session starts cheaper, one session's care to lose nothing. Leave it: no risk now, the cost stays. Pick: lean it, between licensing's two steps.
- **Whether the staging sign-in steps** in this public repo should move to `docs/private/`. Move: less about staging in public. Leave: they hold no key, and git's history keeps them anyway. Pick: leave.
- **A cloud session for one MechFrame job** (asked 2026-12-16): it would work while this PC is off, but the rules in `C:\DEV` would need writing into the repo first. Pick: not before v1.0.

## Notes

- **IDs:** the main lane has decisions 0119 and 0120, and `licensing_0002`, `kernel_0025`, `shop_0003`, `discography_0005`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`. The side lane has 0109 and 0110, and `community_0005`, `embeds_0001`, `kernel_0020`, `kernel_0024`. The next kernel build is `dev.12`.
- **Pillow** (decision 0116): pip-audit lets CVE-2026-137940 pass until **2027-01-15, and CI fails on every PR after that.** 13.1 is planned for 2027-01-02; 13.0.0 was the newest on 2026-12-29.
- **Traps met in M5k:**
  - The targeted set misses `kernel/tests/auth/test_tables.py`, which wants an index on every foreign key of every module: run it whenever a table is added.
  - Two modules' schemas of one name change each other's committed OpenAPI: give a module's classes names of their own.
  - Auto-fix can be turned on for a PR only once the owner counts it as the session's ("Linked by Claude" on its row).
- **Still true:** no full local suite before a push; CI's full suite gates landing (25 to 40 minutes), and Auto-fix doesn't wake on success. A message to a VM Website session waits until the owner lets it through. The first PR to go green lands after telling the other lane; the second merges `main`, runs its set and pushes once.

## Warnings

- **Staging's shop charges real cards.** Never place an order or a refund there, and never press Open it: the owner does.
- Nothing from VybeSite's `dev plans\` or `snapshots\`.
- Never edit `C:\DEV\VM Website`, never type a key for the owner, never create a third-party account, and never apply a site's `railway.ts`. CI's security gates are the owner's to edit.
- No suite calls Stripe or a real OAuth provider: the harness's fakes.
