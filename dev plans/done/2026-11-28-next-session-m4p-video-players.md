# Next session, main lane (M4p): comments' board check, then ask C with P1 and P2

Run from `C:\DEV\AI-DevKit`, the main checkout, on `main`. Follow this file from section 4.

## 1. The project

MechFrame (`CLAUDE.md`, `SPEC.md`), public at mechframe/mechframe. Vibrant Mindz's steps are the "site" phase of `docs/progress.json`, and VM Website runs its staging.

## 2. Rules not in a CLAUDE.md

- **You're the main lane** ("Two lanes" in `CLAUDE.md`). Tell the side lane before and after every e2e run.
- **Your files:** comments, reactions, media, featured, discography, a video player, the kernel and the kit.
- **Not yours:** `modules/roster/`, the side lane's.
  - Before you edit a kernel file both lanes may touch, tell the side lane. Those files are `kernel/backend/kernel/__init__.py`, `modules.py` and `app.py`, `schema/module.schema.json`, and SPEC 6 to 8.
- **VM Website:** send the newest Dev session each PR number when you push and again when it lands. Never edit `C:\DEV\VM Website`.
- **The owner's call:** each contract, Railway, CI's security gates, any third-party account or key, and removing worktrees.

## 3. State (verify it)

Checked 2026-11-28, about 18:00 Eastern (23:00 UTC):
- **`main`:** 018998e (#175), then this handoff's docs PR (`docs/m4o-handoff`). Land that PR first if it's still open. No other PR is open.
- **Worktrees:** only the detached `discography-0-1-0`.
- **Versions:** comments 0.1.0, reactions 0.2.0, blog 0.1.9, discography 0.1.5, embeds 0.1.2, featured 0.1.0, media 0.1.4.
- **Progress:** v1.0 is at 83%. Step 3 has only roster left, in the side lane.

## 4. The job, in order

1. **Comments' board check:** VM Website sends its items against `Post.dc.html` and `AdminComments.dc.html`.
   - Fix them as comments 0.1.1, in one small PR, each fix with a test seen failing first.
   - If nothing has come in yet, start item 2 and fold the check in when it arrives.
2. **One contract for ask C with P1 and P2** (the owner, 2026-11-28: "Main lane, with C"). Copy `C:\DEV\_templates\feature-CONTRACT.md` into `dev plans/contracts/video-and-players.md`. It goes to the owner before any code. The sources are in VM Website's `dev plans\`:
   - **C:** `2026-11-28-ask-c-uploaded-video.md`, under `contracts/player-sources.md`. It changes decision 0054 and discography's non-goal.
   - **P1 and P2:** `2026-11-28-ask-players-places-upload.md` (at 0d9f136), with the board `AdminPlayers.dc.html`, canvas 125.
     - P1 puts Upload a track in Players' Add track. Each file becomes a single, live once its stream file is made.
     - P2 has the site name its own players and where each one shows.
   - **The shared seam:** featured asks a type's module to make a thing from an uploaded file, which serves both C's videos and P1's tracks. Use the skill `mechframe-hook-designer`.
3. **Build it** once the owner approves it, in the PRs the contract names, each `module-contract-lint`ed. Before a module push, run `tests/` and `kernel/tests/contract/`.
4. **Close out** at a natural break past ~400K tokens. Both lanes' prompts are yours to write, and you fold the side lane's Result into the handoff.

## 5. Ask the owner, don't decide

- The contract's questions, above all decision 0054's change and the shape of the hook.
- Removing `discography-0-1-0`, and the two memory notes marked "can be deleted".

## 6. Environment and traps

- **Full Python suite:** about 30 minutes. Merge `main` first, then run it in the background: `$env:PYTHONUTF8 = "1"; $env:MECHFRAME_REQUIRE_DB = "1"; .venv\Scripts\python.exe -m pytest -q`.
- **E2E:** `npm run build`, then `node node_modules/@playwright/test/cli.js test <spec> --workers=1`.
- **CodeRabbit skips a PR over 100 files.**
- More traps are in `docs/HANDOFF.md`, under Notes.

## 7. Evidence and next IDs

- **Evidence:** `docs/HANDOFF.md`, and the "Changes after approval" section of `dev plans/contracts/comments.md`.
- **Your IDs:** decisions 0080 to 0089; migrations `kernel_0017`, `kernel_0018`, `media_0002`, `featured_0002`, `discography_0003`, `comments_0002` and `blog_0002`.
- **The side lane's IDs:** decisions 0076 to 0079; migrations `roster_0001`, `kernel_0019` and `embeds_0001`.
- PR numbers come from GitHub just before each push.

## 8. Candidates for `knowledge/`

- A one-click unsubscribe posted from a webmail page in the reader's browser is a cross-site write. Route it under the module's `webhooks/`, which the same-origin guard lets through. Because the guard doesn't check there, the route must check its own secret token from the link.
- A module's first migration grants its default roles.
