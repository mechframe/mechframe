# Main lane (M5d): DA16 and the account pages' parity, one PR

Written 2026-12-11 at M5c's close, from the verified state. Main checkout `C:\DEV\AI-DevKit`, on `main`. The side lane runs beside you (`CLAUDE.md`, "Two lanes"); its prompt is `dev plans/2026-12-11-side-lane-m29-anyof-landing.md`.

## 1. The project

MechFrame: website modules an agent copies into a site (`CLAUDE.md`). Nothing of MechFrame's is deployed. VM Website (`C:\DEV\VM Website`, its own sessions) builds the first site from `main`.

## 2. Rules beyond the CLAUDE.md files

- **DA16 is a seam** (`defineSite`, the account page). Decision 0093 (DA9's `leaveOff`) is the pattern: the owner picked its shape from options, then came a decision record, SPEC's line and one kernel PR. Put DA16's shapes to the owner the same way, each with its pros and cons, before code.
- **Board work lands on VM Website's measure,** at 1440 and 390, as with #229.
- **The owner's word, not yours:** the freeze (decision 0091), step 10's timing, anything outward-facing.

## 3. The state (verified at M5c's close)

- **`main`:** M5c's docs PR on af57a707 (#241, K2 step 11, account deletion, decision 0096). The checkout is on `main`.
- **Open:** the side lane's #242, `feat/admin-any-permission` (decision 0097), pushed once #241 landed. Run `gh pr list` to see where it stands.
- **Deployed:** nothing of MechFrame's.
- **Contract suite:** step 11's 5 cases pass, and 3 wait on step 10's API keys. Progress is 87% (54 of 62).
- **Half-done:** nothing in the main lane.

## 4. The job, in order

1. **DA16** (VM Website, 2026-12-11, sent with the owner's OK). `kernel/web/src/account/AccountPage.tsx`'s `PAGES` is fixed to four pills: Profile, Sign-in and security, Notifications and Activity. VM Website draws its own `/account/downloads` page (downloads' `useMyDownloads`), and its board (canvas 162, `Downloads.dc.html`) draws the four pills, then Downloads as the current one. The kernel's own four pages can't link to it.
   - **Shapes to put to the owner:**
     - (a) `defineSite`'s `accountPages: [{ to, label }]` beside `leaveOff`, recommended: the site owns the page;
     - (b) a module naming its own page through a slot;
     - (c) both.
   - **Drawing:** after the four, in the site's order, as NavLink `end`, so aria-current works as it does now.
   - **Wait** for the side lane's anyOf PR to land, or merge it, since both touch `kernel/web/src/modules.ts`.
   - **Tests first:** `modules.test.ts`'s leaveOff tests and `Account.test.tsx`.
   - **The rest:** the template's `site.ts`, decision 0098 and SPEC's change log.
   - **In the same PR, the account pages' parity** (VM Website's AC1, AC3, AC4, AC7 and AC10, the owner's "Split", 2026-12-11). Its record, read-only: `C:\DEV\VM Website\dev plans\2026-12-11-account-pages-parity.md`. They are measured against `Account.dc.html` and `AccountProfile.dc.html` at 1440 and 390:
     - AC1: 1360 px of content at 1440, so `.mf-account`'s padding goes outside its 85rem;
     - AC3: 56 px above and 120 below at 390, not 40 and 80;
     - AC4: cards padded 1.75rem at every width;
     - AC7: the On and Now pills neutral (rgba(242,239,232,.07)) with only the dot coloured, On VOLT #36B4FF and Now FIRE #FF7A1F (the tone names are yours), at line height normal;
     - AC10: the dialogs' fields in the site look (label, hint above, 54 px field, error below; the record has the sizes).
   - **Push,** then send VM Website (session "VM Website Dev 45") the PR's number and head. It lands on VM Website's measure.
2. **K2 step 10** (invites, then API keys), contract first, when the owner says. Do step 9's web once VM Website's sign-in boards are drawn.
3. **Fold the side lane's Result** into the next handoff, and add decision 0097 to step 5's progress row once #242 is on `main`.

## 5. Ask the owner, don't decide

`docs/HANDOFF.md`'s open questions: the freeze, step 10's timing, Google on staging, the side lane's kernel asks, guest erasure, Stripe's test keys, the bucket's CORS, clean-up and wording.

## 6. Environment and traps

- **Commands:** `CLAUDE.md` and `docs/COMMANDS.md`. Run Python as `.venv\Scripts\python.exe -m ...` and npm as `npm.cmd`.
- **The targeted set before a push** includes Vitest and the whole of each test file you touch.
- **A docs PR still runs the tests that read `CLAUDE.md` and `AGENTS.md`** (`tests/`), and `test_progress.py`: run them before you push.
- **Review bots:** push once, batch the fixes, then reply to each thread and resolve it by its id.
- `CLAUDE.md` is 166 lines: offer to lean it (`C:\DEV\LEAN-CONTEXT-PROMPT.md`) unless the owner says not now.

## 7. IDs and evidence

- **Main lane:** decisions 0091 (the freeze's), 0098 (DA16's) and 0099; migrations `kernel_0022`, `shop_0002`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`.
- **Side lane:** decision 0079; `community_0003`, `discography_0004`, `embeds_0001`, `kernel_0020`.
- **Step 11's evidence:** #241's body, `dev plans/contracts/k2-lifecycle.md`'s "Changes after approval", decision 0096.

## 8. Promotion candidates

- **`asyncio.shield`** keeps work alive past a timeout only while something holds the task. Keep a module-level set, and await it in tests, or an asyncpg connection leaks.
- **`FOR KEY SHARE`** (`with_for_update(read=True, key_share=True)`) holds a row against a delete without blocking ordinary updates.
- **A sentinel address the validator refuses** (`<id>@account.invalid`) beats a reserved TLD, which rows stored earlier may already hold.
