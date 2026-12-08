# Next session, main lane (M5a): downloads 0.1.2, the gate's calls, then K2's steps 9 to 11

Written 2026-12-07 at M4z's close, from the verified state. Start in the main checkout, `C:\DEV\AI-DevKit`, on `main`.

## 1. The project

MechFrame: website modules an agent copies into a site's repo (`CLAUDE.md`, `SPEC.md`). Nothing of it is deployed. The first real site, Vibrant Mindz, is built in its own session (`C:\DEV\VM Website`): read it, never edit it.

## 2. Rules beyond the CLAUDE.md files

- **No suite calls Stripe** (`harness/stripe_fake.py`). Never type a key, create an account or put a key in chat.
- **Board parity** is VM Website's items with the owner's calls. A seam change (kernel contract, manifest field, another module's answer) asks the owner.
- **Auth is a seam:** K2 starts from a one-page contract (`_templates/feature-CONTRACT.md`), built only once the owner approves it.
- **Before a push:** tests first, a mutant, `module-contract-lint`, the targeted set. **E2E** with `--workers=2`; tell the side lane before and after.
- **The freeze is the owner's word** (a decision record and SPEC's change log).

## 3. The state (verified at the close)

- **`main`:** this docs PR (#230) on `d9ef5fa` (#229, the side lane's account pages) on `b7157bd` (#228, shop 0.1.3). The checkout is on `main`, clean.
- **Open PRs:** none.
- **Progress:** 85% (53 of 62). Step 5 closes with the freeze and the site's launch.
- **Deployed:** nothing of MechFrame's; VM Website takes shop 0.1.3 next. **Half-done:** nothing.

## 4. The job, in order

1. **downloads 0.1.2**, VM Website's board check of 0.1.1, DA1 to DA9: `C:\DEV\VM Website\dev plans\2026-12-07-downloads-012-ask.md`, measures in `...-take-downloads-011.md`. `modules/downloads/` is yours until it lands (the side lane agreed). One PR, each item tested as `modules/shop/tests/e2e/boards.spec.ts` measures, at 1440 and 390. DA9 is a site option of downloads' own (hook 12, decision 0082), the card staying when none is given. **The owner wants it measured before merge** ("Measure first", relayed by VM Website): send VM Website the PR number and head at push, hold the landing for its word, then send it the sha. `GET /mine` has no cursor (SPEC's lists, #221): page it here or keep it as a Known limit. Later shop items go in shop 0.1.4 the same way.
2. **The gate's calls:** "For the owner" in `dev plans/2026-12-06-v1-gate-evidence.md`. The freeze (decision 0091) only on their word, after the side lane's community gaps.
3. **K2's steps 9 to 11** (decision 0029): 9 (OAuth) and 11 (deletion with grace, data export, abuse protection, the remaining security mails) before the site's launch; 10's invites were due before the site's step 4, which went out without them (their timing is the owner's call), its API keys after. Ask first; then the contract, then the build from SPEC 14.13's expected failures (`kernel/tests/contract/`).

## 5. Ask the owner, don't decide

`docs/HANDOFF.md`'s open questions: the gate's five, K2's start, the side lane's two kernel asks, a public `is_live`, guest erasure, Stripe's test keys and webhook, the bucket's CORS, clean-up, two wordings. Also kernel contracts: hook 11's delete racing a new reference; "any of" permissions on admin routes. Community's open items: CM3's Artists as links; two Vibrant Mindz phrases in every theme.

## 6. Environment and traps

- **Commands:** `CLAUDE.md`, `docs/COMMANDS.md`. Marketplace specs: `node node_modules/@playwright/test/cli.js test --project=marketplace --no-deps --workers=2`.
- **Another PR without leaving your branch:** a scratch worktree in the scratchpad, removed after landing.
- **Other projects' builds starve the e2e server** (start past 120 s): check CPU by process first. A throwaway config in `test-results/e2e-config/` with a longer `webServer.timeout` must keep the repo's `testIgnore`.
- PowerShell eats double quotes in a GraphQL query: pass variables. `npm run api:check` fails locally on CRLF alone. mypy project-wide only.

## 7. IDs and evidence

- **Main lane:** decisions 0091 (the freeze's record), 0093; migrations `shop_0002`, `comments_0002`, `blog_0002`, `kernel_0018`, `media_0003`, `downloads_0002`.
- **Side lane:** `modules/community/`, not to be touched here; decisions 0079, 0090, 0092; `community_0002`, `community_0003`, `discography_0004`, `embeds_0001`, `kernel_0020`.
- Memory: `C:\Users\vybec\.claude\projects\C--DEV-AI-DevKit\memory\MEMORY.md`.

## 8. Promotion candidates

- Hold each module to a coverage floor from one run's JSON report; `include_namespace_packages` when packages sit under plain folders.
- Check a doc's required sections in CI, fences read as CommonMark does, with a path filter for doc-only changes.
- Merge a board's picture column into its name cell when one head spans both: one head over one cell for a screen reader.
