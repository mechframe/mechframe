# Side lane (M16): roster, step 3's last module, contract first

Start this in a **worktree** under `.claude/worktrees/`, on its own branch from `main` ("Two lanes" in `CLAUDE.md`). Read this file from the main checkout's `C:\DEV\AI-DevKit\dev plans\`, because the worktree's copy may be older. Follow it from section 4.

## 1. The project and your lane

MechFrame (`CLAUDE.md`, `SPEC.md`), public at mechframe/mechframe. The first site, Vibrant Mindz, is built in VM Website's own session.

You're the side lane. The main lane takes VM Website's comments check, then ask C with P1 and P2.

Roster came to this lane as the main lane's call at the close of session M4o. If the owner moves it back, stop and say so.

## 2. Yours, and not yours

- **Yours:** `modules/roster/`, made from the scaffold `modules/_roster/`, and its contract, `dev plans/contracts/roster.md`.
- **Not yours:**
  - comments, reactions, media, featured and discography;
  - the kit;
  - `docs/HANDOFF.md`, `CLAUDE.md`'s state sections, and republishing the ledger. Your PR still runs `python -m tools.progress`, which rewrites `docs/PROGRESS.md` and `dev plans/progress-ledger/rows.json` in the repo, as M15's did. The main lane uploads those rows to the published ledger once they're on `main`.
- **The kernel:** if the owner brings the profile-tabs hook forward, it's yours. Put it in a new file of its own.
  - Before you edit a shared kernel file, tell the main lane (the newest "AI DevKit Development" session in the main checkout). The shared files are `kernel/backend/kernel/__init__.py`, `modules.py` and `app.py`, `schema/module.schema.json`, and SPEC 6 to 8.
- **Generated files:** your PR makes its own; `docs/COMMANDS.md` says which to run.
  - After merging `main`, take main's copies and make them again.
  - In SPEC's change log, keep main's lines and add yours.

## 3. State (verify it)

Checked 2026-11-28, about 18:00 Eastern (23:00 UTC):
- **`main`:** 018998e (#175), then the main lane's handoff PR.
- **Built:** comments 0.1.0, reactions 0.2.0, blog 0.1.9 and portfolio 0.1.0 (with `portfolio.piece.add` and `.manage`, decision 0074).
- **Hooks:** item references (hook 11) is in. Profile tabs is still "todo".
- **Your PR** adds its number to step 3's `prs`. When roster lands, step 3 is done.

## 4. The job, in order

1. **Roster's contract.** Copy `C:\DEV\_templates\feature-CONTRACT.md` into `dev plans/contracts/roster.md`, with the skill `mechframe-module-extractor`. It goes to the owner before any code. Its sources, all read-only:
   - the scaffold `modules/_roster/`;
   - `docs/plans/vibrant-mindz-module-plan.md`, and the profile-tabs hook in `docs/plans/module-roadmap.md`;
   - decisions 0072 and 0074;
   - the boards in `C:\DEV\VM Website\design\site\`: `Collective`, `Artist`, `AccountProfile`, `AdminMembers` and `AdminMember.dc.html`;
   - VM Website's `dev plans/2026-11-23-wordpress-addresses.md`.
2. **Build it** in one PR, linted with `module-contract-lint`. Before the push, run:
   - `python -m tools.validate_schemas`;
   - `tests/` and `kernel/tests/contract/`;
   - `mechframe add roster`, then `mechframe check`, on a fresh site.
3. **Report** in this file's section 9, Result, and in the PR, never in `docs/HANDOFF.md`. Send VM Website's newest Dev session the PR number when you push and again when it lands.

## 5. Ask the owner, don't decide

- Does the profile-tabs hook come forward now, or does roster gather a member's work through item references alone?
- Does a member get permission to edit their own profile, separate from staff's `roster.profile.manage`?
- The rest of the contract's questions.

## 6. Environment and traps

- **The worktree** uses the main checkout's `.venv` python and a junction to its `node_modules`. Remove the junction (`cmd /c rmdir`) before `git worktree remove`.
- **Playwright:** use a throwaway config inside the worktree's ignored `test-results/` (memory note "Worktree Playwright config"). Tell the main lane before and after each e2e run.
- **Your suites:** roster's own, `tests/`, `kernel/tests/contract/`, lint and types. CI's full suite gates the PR.
- **Traps the main lane met:**
  - a module's first migration must grant its `default_roles`;
  - two modules' answer models with one name make the site's OpenAPI rename one;
  - a manifest's `summary` is 120 characters at most.

## 7. Evidence and next IDs

- **Your IDs:** decisions 0076 to 0079; migrations `roster_0001`, `kernel_0019` and `embeds_0001`.
- **The main lane's IDs:** decisions 0080 to 0089, and its migrations, listed in `docs/HANDOFF.md`.
- PR numbers come from GitHub just before each push.
- **Evidence:** `docs/HANDOFF.md`, and the last side-lane Result, in `dev plans/done/2026-11-28-side-lane-m15-bandcamp.md` §9.

## 8. Candidates for `knowledge/`

- Add any you find to your Result, and the main lane folds them in.

## 9. Result
