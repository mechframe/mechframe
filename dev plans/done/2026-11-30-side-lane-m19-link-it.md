# Side lane (M19): discography's "Link it", a credit linked to a member

Start this in a **worktree** under `.claude/worktrees/`, on its own branch from `main` ("Two lanes" in `CLAUDE.md`). Read this file from the main checkout's `C:\DEV\AI-DevKit\dev plans\`, since the worktree's copy may be older. Follow it from section 4.

## 1. Your lane

You're the side lane (the project is in `CLAUDE.md`).
- The main lane does featured 0.2.1 (the picker's uploads), then media 0.2.1 and the e2e bucket, from `dev plans/contracts/video-and-players.md`.
- You take discography's "Link it": on the Credits board, a credit's name not linked to a member gets a way to link it to a roster member, through hook 11's `roster.profile` (`dev plans/contracts/discography.md`, "Changes as built": "no Link it until roster"; `dev plans/contracts/roster.md` §4 and §8, 7).

## 2. Yours, and not yours

- **Yours:** `modules/discography` alone, and its contract.
- **Not yours:** roster (read its `refs.py`, never edit it), featured, media, comments, the kit, the kernel; `docs/HANDOFF.md`, `CLAUDE.md`'s state sections and the published ledger. Your PR still runs `python -m tools.progress` and adds its number to the step its contract names.
- **Generated files:** after merging `main`, take main's copies and make them again (`docs/COMMANDS.md`).

## 3. State (verify it)

Checked 2026-11-30, about 19:45 Eastern (00:45 UTC on 1 December):
- **`main`:** 3457ade (#187, the side lane's discography 0.1.6).
- **Built:** discography 0.1.7 (0.1.6's singles, #187; 0.1.7 only widened its media range for media 0.2.0, #188); roster 0.1.3 with `refs.py`'s `roster.profile` ("Members"), its line the member's line, its path `/collective/<slug>` while shown.
- discography's migrations are `discography_0001` to `_0003`.

## 4. The job, in order

1. **Contract first** (`_templates/feature-CONTRACT.md`, decision 0008): `dev plans/contracts/discography-link-it.md`, for the owner to approve before any code.
   - **What a link is:** on a person (`discography_person`?) or on each credit.
   - **How it's stored:** `{ref_type, ref_id}` as featured keeps a reference, so discography doesn't require roster.
   - **What the Credits board and the release pages show:** a linked name goes to `/collective/<slug>` while the member is shown.
   - **What a deleted or hidden member does:** roster emits `roster.profile.deleted`.
   - **Whether the profile-tabs hook (hook 10) comes in:** recommended no, it waits for wave 2b.
   - Give each open question a recommendation. Check VM Website's Credits board (`design\site\AdminCredits*.dc.html`) for its "Link it" state.
2. **Once approved:** tests first (access, the link through `kernel.refs.find` and `pick`, a deleted member let go), then `discography_0004` if a column is needed, the web, and records (CHANGELOG, MODULE.md, the contract's changes, decision 0085 if it settles something).
3. Run `tests/`, `kernel/tests/contract/` and discography's own suites, lint and types. CI's full suite gates the PR.
4. **Report** in the PR and in section 9. Tell VM Website's newest Dev session the PR number at the push and the landing.

## 5. Ask the owner, don't decide

- The contract's open questions; nothing is built before its approval.

## 6. Environment and traps

- **"Two lanes" in `CLAUDE.md`:** the worktree, its `node_modules` junction, one e2e run and one full suite at a time.
- **Patch scripts:** write them with the Write tool and run them with `python -I <file>`. Heredocs decode backslashes.
- **A version bump** makes `openapi.json`'s `info.version`, `docs/HOST-VARIABLES.md` and `catalog.json` stale: bump first, then regenerate. A 0.x minor bump also needs every dependent's range widened.
- **Review bots:** cubic is out of quota until 18 December; ask Codex again with `@codex review`. Push once, then fixes batched.

## 7. IDs

- **Yours:** decisions 0085, 0078 and 0079; `discography_0004`, `kernel_0019`, `embeds_0001`.
- **The main lane's:** 0084 and 0086 to 0089; `featured_0003`, `comments_0002`, `blog_0002`, `kernel_0018`, `media_0003`.
- PR numbers come from GitHub just before each push.

## 9. Result

2026-12-01, the side lane, on `feat/discography-link-it` (#193):
- **The contract** (`dev plans/contracts/discography-link-it.md`): the owner approved it as recommended, all six answers.
- **discography 0.1.8, "Link it":** a credited name links to a roster member through hook 11. No migration, no decision record, nothing in the kernel, SPEC or roster. Unused, still the side lane's: decisions 0085, 0078 and 0079; `discography_0004`, `kernel_0019`, `embeds_0001`.
- **Run locally:** discography's Python and web suites, its two end-to-end specs (12 of 12), ruff, black, mypy, ESLint and tsc.
- **For VM Website's session:** take 0.1.8; its seed can call `discography.public.link_member(db, "petro", <petroTHAdestroyer's id>)` and add Catalyst to that member's work (a link alone doesn't put it on their page); its own Release view links a credit where `path` is set.
- **For the main lane:** fold this into the next handoff.
