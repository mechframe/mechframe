# Side lane (M22): community 0.1.0, carried on

Written 2026-12-03 at the main lane's M4w close. Start in the side lane's worktree, `C:\DEV\AI-DevKit\.claude\worktrees\community-backend-0-1-0-b2a4bd` (branch `claude/community-backend-0-1-0-b2a4bd`). If it's gone, look for that branch (`git branch --list claude/community-backend-0-1-0-b2a4bd`, then `git ls-remote origin` for it): its commits weren't pushed at the close, so when it's there, attach a worktree under `.claude/worktrees/` to it (`git worktree add <path> claude/community-backend-0-1-0-b2a4bd`). Only when the branch is gone too, start a worktree on a new branch from `main`, and tell the owner the earlier work is missing. You are the side lane (`CLAUDE.md`, "Two lanes"). The main lane builds shop 0.1.0 next in the main checkout. Tell it before and after every e2e run.

## The job

**Community 0.1.0 is the same job,** and `dev plans/2026-12-02-side-lane-community-build.md` still holds: the files, the IDs, the rules, and its "Result" section if the last session wrote one. Read it first. It lays out the drawings, the backend, the web, and one PR.

## What changed since that prompt (verified at the close)

- **payments 0.1.0 is on `main`** (#211, 9aa46d5). It adds a kernel change in `kernel/backend/kernel/modules.py` (`InstalledModule.own_route`, `load_module`) and a check in `kernel/tests/test_modules.py`'s `test_load_module_builds_a_module_from_its_fixed_names`.
  - Merge `main` into the branch before the push.
  - Make the generated files again (`catalog.json`, the OpenAPI specs and `schema.ts`, `package.json`'s `api:*`, `docs/HOST-VARIABLES.md`, `docs/progress.json` then `python -m tools.progress`).
- **The main lane OK'd one kernel change in community's PR:** `get_db` and `module_is_on` take `HTTPConnection`, so a module's socket opens, with a kernel test, commit 55e2126.
- **At the close** the branch's head was f066b25 (MODULE.md and the changelog), not pushed. Check `git log` and `git status` before anything else: another session may have moved it since.

## Files and IDs

- **As in the earlier prompt:** yours are `modules/community/`, `moderation.py`'s `FILTER_REASONS`, `get_db`'s and `module_is_on`'s annotations, SPEC's rows and decision 0085. The main lane's are `modules/payments`, `shop`, `downloads`, the harness's Stripe files, the handoff, `CLAUDE.md`/`AGENTS.md` and the ledger.
- **IDs:**
  - **Yours:** decisions 0085 and 0079; migrations `community_0001`, `discography_0004`, `embeds_0001` and `kernel_0020`.
  - **The main lane's:** 0087 to 0089, and `shop_0001`, `downloads_0001`, `kernel_0018`.

## Rules

- **Pushing:** run the targeted set before the push, not the full suite. Get the PR number from GitHub just before pushing (#211 is taken), and send it to VM Website's newest Dev session at the push and at the landing.
- **Landing:** one chain: fetch, the ancestor check, push to main, and only then delete the branches. Ask the main lane before landing if it's waiting on CI.
- **Reporting:** in the PR and in the earlier prompt's "Result" section. The main lane writes the handoff.
