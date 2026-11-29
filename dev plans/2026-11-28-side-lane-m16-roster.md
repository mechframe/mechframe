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

2026-11-29, side lane M16 (worktree `roster-contract-owner-a7eeaa`, branch `claude/roster-contract-owner-a7eeaa`).

- **The contract,** `dev plans/contracts/roster.md`: approved by the owner on 2026-11-29 as recommended, the disciplines kept as a filter ("I can work that out with the VM Website agent"). Its "Changes after approval" and "Changes as built" say what moved.
- **roster 0.1.0** (PR #177, decision 0076, migration `roster_0001`): profiles hidden until shown, in staff's order; a line, disciplines (`roster_discipline`, the Collective page's `?discipline=` filter), a bio, a badge, a photo from media, up to 8 links; a member's work picked through item references and shown in tabs the settings' `tab_names` name; slug moves; `roster.profile.edit` for a member's own page and `roster.profile.manage` for staff; Members, a profile's editor at `/admin/roster/<id>`, the Collective page, a member's page, the Settings section; refs (`roster.profile`), search, server copy (`ProfilePage`), export and erase.
- **Gates run here:** roster's suites (73 Python at 97% coverage, 16 Vitest, 2 e2e in both themes, axe clean at 1440 and 390, the e2e run told to the main lane before and after); the race test checked with a mutant without the lock; `tests/`, `kernel/tests/contract/` and `kernel/tests/test_app.py`; ruff, black, mypy, ESLint and tsc; `python -m tools.validate_schemas`; `mechframe add media`, `add roster` and `check` on a fresh site (passed); module-contract-lint (one note: the public list is capped at 200, not paged, as approved). CI's full suite gates the PR.
- **For the main lane:** `docs/progress.json` gives step 3 this PR and keeps it at next: as steps 1 and 2 did, it closes with its tests, VM Website's board checks of comments and roster (cubic on #177). Flip it to done in your handoff once they pass. Two follow-ups outside this PR: discography's Credits board links a credit to a member through `roster.profile` (discography's own PR); VM Website's seed gives its artist role `roster.profile.edit` and `media.image.upload` (not `manage`), makes the seven members and `tab_names` (`discography.release` and `.track` as Music, `portfolio.piece` as Art, `blog.post` as Posts), and points its own Collective view and homepage ring at `@/modules/roster/public`, with the discipline filter's look worked out with the owner.
- **Candidates for `knowledge/`:**
  - After `git mv` of a module folder, mypy's cache can answer "Module has no attribute" for a correct import; `rm -rf .mypy_cache` clears it.
  - `git add -A <path> <gone path>` fails on the gone pathspec and stages nothing new, so the commit holds only what was staged before: add only paths that exist.
  - Answer model names are global across a site's modules (the trap in §6): check a new module's against every `openapi.json` before generating.
