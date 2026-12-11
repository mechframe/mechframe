# Main lane (M5c): K2 step 11's contract

Written 2026-12-08 at M5b's close, from the verified state. Main checkout `C:\DEV\AI-DevKit`, on `main`. The side lane runs beside you (`CLAUDE.md`, "Two lanes"); its prompt is `dev plans/2026-12-08-side-lane-m28-community-then-221.md`.

## 1. The project

MechFrame: website modules an agent copies into a site (`CLAUDE.md`). Nothing of MechFrame's is deployed; VM Website (`C:\DEV\VM Website`, its own sessions) builds the first site from `main`.

## 2. Rules beyond the CLAUDE.md files

- **Auth is a seam.** Step 11's contract comes first, from `C:\DEV\_templates\feature-CONTRACT.md`, as `dev plans/contracts/k2-lifecycle.md`. The owner approves it before any code. Each open question gives every option's pros and cons.
- **Tests first** from the contract suite's waiting cases: step 11 owns 5 of the 8 (`POST /api/auth/account/delete`'s two step-up cases, the delete hooks, the 14 days, a sign-in cancelling a deletion). Run skill `auth-threat-model-checklist` on the contract and again before the push.
- **The owner's word, not yours:** the freeze (decision 0091), step 10's timing, anything outward-facing.

## 3. The state (verified at M5b's close)

- **`main`:** #238 (CI's Python job to 45 min; a payments test's flake) on the close-out's #237 and 8f042b23 (#235, step 9's backend). The checkout is on `main`, clean.
- **Open:** the side lane's #236 (community 0.2.1, `feat/community-021`, 9ecc4540 at the close), being fixed for two CodeRabbit findings. Run `gh pr list` to see where it stands.
- **Deployed:** nothing of MechFrame's. VM Website's staging runs its own copy.
- **Contract suite:** the 11 OAuth cases pass. 8 still wait: 5 on step 11, 2 on step 10's API keys, 1 on both. Progress: 85 % (53 of 62).
- **Half-done:** nothing in the main lane. Step 9's web waits for VM Website's boards.

## 4. The job, in order

1. **Write step 11's contract** (the owner chose it next, 2026-12-08, over step 10's invites and Google on staging). Scope it from SPEC 14.6 (abuse protection), 14.7 (lifecycle: deletion with its 14-day grace, data export) and 14.4's step-up, plus the remaining security mails (skill `auth-threat-model-checklist`, §8). Read what's already built before you write: `kernel/backend/kernel/auth/exports.py` (hook 7's data export), `kernel/backend/kernel/privacy.py`, `auth/accounts.py`, `auth/unverified.py`. Say what exists, what's new, the migration (`kernel_0021`), and the 5 contract cases each part turns green. Send it to the owner for approval.
2. **On approval, build it test-first**, one PR (two if the contract splits abuse protection from deletion).
3. **Step 10** (invites, then API keys) only after, contract first, when the owner says.

## 5. Ask the owner, don't decide

`docs/HANDOFF.md`'s open questions: the freeze; step 10's timing; Google on staging (the owner saves the keys in Settings → Sign-in once VM Website's buttons are in); the side lane's two kernel asks; a public `is_live`; #221's two kernel contracts; guest erasure; Stripe's test keys and webhook; the bucket's CORS; clean-up; wording.

## 6. Environment and traps

- **Commands:** `CLAUDE.md`, `docs/COMMANDS.md`. Python as `.venv\Scripts\python.exe -m ...`, npm as `npm.cmd`.
- **The targeted set before a push** includes Vitest (`npm.cmd test`) and the whole of each test file you touch. M5b skipped both once, and CI caught them: the Activity pages' words for new audit actions, and `test_openapi.py`'s list of chosen redirects.
- **A new kernel setting** goes in `templates/site/.railway/railway.ts` and `.env.example`, then `python -m tools.host_variables`.
- **Review bots:** push once, batch the fixes, reply and resolve by thread id.

## 7. IDs and evidence

- **Main lane:** decisions 0091 (the freeze's) and 0096; migrations `kernel_0021`, `shop_0002`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`.
- **Side lane:** decisions 0079, 0092 and 0097; `community_0003`, `discography_0004`, `embeds_0001`, `kernel_0020`.
- **Step 9's evidence:** #235's body (threat review, mutants, review fixes); `dev plans/contracts/k2-oauth.md`'s "Changes after approval"; decision 0095.

## 8. Promotion candidates

- A redirect route needs the OpenAPI test's chosen-redirects list, not only its typed-answer check.
- `test_oauth.py`'s `_site` pattern: blank host credentials by default, clean up saved settings in a `finally`.
