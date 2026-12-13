# Main lane (M5e): K2 step 10's contract, invites then API keys

Written 2026-12-11 at M5d's close, from the verified state. Main checkout `C:\DEV\AI-DevKit`, on `main`. The side lane runs beside you (`CLAUDE.md`, "Two lanes"); its prompt is `dev plans/2026-12-11-side-lane-m30-kernel-asks.md`.

## 1. The project

MechFrame: website modules an agent copies into a site (`CLAUDE.md`). Nothing of MechFrame's is deployed. VM Website (`C:\DEV\VM Website`, its own sessions) builds the first site from `main`.

## 2. Rules beyond the CLAUDE.md files

- **Contract first** (`C:\DEV\knowledge\decisions\0008-feature-contracts.md`): one page from `C:\DEV\_templates\feature-CONTRACT.md`, shaped like `dev plans/contracts/k2-lifecycle.md`, as a docs PR, its choices put to the owner. Build nothing until it's approved.
- **The owner gave the go** for step 10 on 2026-12-11 ("after this PR lands"). The freeze (decision 0091) and anything outward-facing are still the owner's word.
- **Auth work starts from the contract tests** (SPEC 14.13); the contract carries a threat review (`auth-threat-model-checklist`).

## 3. The state (verified at M5d's close)

- **`main`:** M5d's docs PR on 042c1b0d (#246: DA16 and the account pages to VM Website's boards, decision 0098). The checkout is on `main`.
- **Open:** the side lane's #247 (`feat/jobs-oldest`, decision 0100). Its part 3, `feat/session-live` (decision 0101), is local, and part 4 (decision 0102, a version for dev builds) is next. Run `gh pr list` to see where they stand.
- **Deployed:** nothing of MechFrame's. VM Website takes `main` into the site in its next session.
- **Contract suite:** `test_every_step_up_action_is_marked`'s 3 API-key cases are `@not_built` (`kernel/tests/contract/test_auth_contract.py:434`); everything else passes. Progress is 87% (54 of 62).
- **Half-done:** nothing in the main lane.

## 4. The job, in order

1. **Step 10's contract**, `dev plans/contracts/k2-invites-and-keys.md`, decision 0099.
   - **Invites first** (SPEC 14.7): single use, 7 days, may name a role. An invite-only site takes no sign-ups until invites exist. The `auth_token` table already has an `invite` purpose. Who can grant a role follows decision 0013. Roster's "Invite an artist" waits on this.
   - **Then API keys** (SPEC 14.9, the `auth_api_key` table in SPEC's table list): `mf_<live|test>_<id>_<secret>`, shown once, SHA-256 stored, scoped to the creator's permissions, 90 days by default, last use recorded, revocable. A key acts with its scopes and its creator's permissions now. Creating one needs step-up (SPEC 14.4).
   - **Census first:** what `kernel/backend/kernel/auth/`, `kernel.auth`'s sign-up mode and the admin's People and Roles already have.
   - **The owner's choices:** where invites are made and their mail; who makes keys, and where; the scopes picker; what `test` keys mean; whether keys wait for a real consumer; whether VM Website draws boards for these screens.
2. **Once approved:** build invites, then keys, one PR each, test-first, with the 3 cases passing. Migrations `kernel_0022` and `kernel_0023`.
3. **Fold in the side lane's results** as its parts land: step 5's row in `docs/progress.json`, then `python -m tools.progress`. Republish the ledger after a step changes.
4. **K2 step 9's web** once VM Website's sign-in boards are drawn.

## 5. Ask the owner, don't decide

Step 10's choices, and `docs/HANDOFF.md`'s open questions.

## 6. Environment and traps

- Bash for `gh` and `git`. Through `npx.cmd`, a `|` in `-g` or `-t` reaches cmd as a pipe: use a pattern without one.
- pytest in the background, output to the scratchpad; the targeted set is `tests/`, `kernel/tests/contract/` and the changed code's tests.
- More traps: `docs/HANDOFF.md`'s Notes.

## 7. IDs

- **Main lane:** decisions 0091 (the freeze's), 0099 (step 10's), 0103 and 0104; migrations `kernel_0022`, `kernel_0023`, `shop_0002`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`.
- **Side lane:** used 0079 and 0100 to 0102; has 0105 and 0106; migrations `community_0003`, `discography_0004`, `embeds_0001`, `kernel_0020`, `kernel_0024`.
- Next PR number: GitHub's highest plus one, read just before the push.

## 8. Promotion candidates (the owner approves)

- A modal `<dialog>` mounted at the app's root is outside every scoped look: name the dialog itself in the look's selector (a web-mockup-parity lesson).
- A sibling session's measure as the landing gate for board parity (VM Website measured #246 twice).
