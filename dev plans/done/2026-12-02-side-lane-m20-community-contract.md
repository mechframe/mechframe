# Side lane (M20): community's contract, ported from VybeMindz

Start this in a **worktree** under `.claude/worktrees/`, on its own branch from `main` ("Two lanes" in `CLAUDE.md`). Read this file from the main checkout's `C:\DEV\AI-DevKit\dev plans\`, since the worktree's copy may be older. Follow it from section 4. M19 (#193, discography 0.1.8) is landed, and its prompt and Result are in `dev plans/done/2026-11-30-side-lane-m19-link-it.md`. The owner confirmed this job on 2026-12-02.

## 1. Your lane

You're the side lane (the project is in `CLAUDE.md`).
- The main lane does media 0.2.1 (the video player), then the e2e bucket PR.
- You take **Step 4, `community`**: Discord-style chat for fans and members, ported from VybeMindz, as `docs/plans/vibrant-mindz-module-plan.md` §8 describes it. This session writes its **contract only**, for the owner to approve; nothing is built before.

## 2. Yours, and not yours

- **Yours:** `dev plans/contracts/community.md`, and `docs/plans/` notes you need. Later, `modules/community` and the scaffold `modules/_community/`.
- **Not yours:** media, featured, comments, reactions (read their contracts and `refs.py`), the kit, the kernel, the e2e harness; `docs/HANDOFF.md`, `CLAUDE.md`'s state sections and the published ledger. Tell the main lane before you need a kernel change.
- **Never copy** from the client folder named in `docs/private/README.md`, or from VybeSite's `dev plans\` and `snapshots\`.

## 3. State (verify it)

Checked 2026-12-02, about 09:00 Eastern (14:00 UTC): `main` is 7f2dbc0 (#193, over #194 and #192). The kernel has notifications, moderation, reactions' `content.reactions` slot, comments' `content.comments` slot and hooks 1 to 8, 11 and 12. Step 3 is done; Step 4 is `todo` in `docs/progress.json`. `docs/private/inventory.md` (not in git) says where VybeMindz's chat can be lifted from.

## 4. The job, in order

1. **Read:** the plan's §8 and §2 (the shared core: notifications, moderation, reactions), `dev plans/2026-11-21-vibrant-mindz-push-plan.md`, `dev plans/contracts/comments.md` and `reactions.md` for the shape of a contract here, and VybeMindz's source through the inventory.
2. **Contract first** (`_templates/feature-CONTRACT.md`, decision 0008): `dev plans/contracts/community.md`: channels, messages, who may post, live delivery (what the stack allows: Postgres-backed jobs, no new broker), moderation and reports through the kernel's, notifications, reactions, the blog bridge (optional), server copy for crawlers, the tables, the routes and each permission. Give every open question a recommendation, and say what's left out (voice, DMs, threads?).
3. **Report** in the PR (docs only: the contract, its README line) and in section 9. Tell VM Website's newest Dev session the PR number at the push and the landing.

## 5. Ask the owner, don't decide

- Every open question in the contract; whether the first release has direct messages, threads or live presence.
- Whether the contract waits for entitlements (hook 9) or ships without paid channels.

## 6. Environment and traps

- "Two lanes" in `CLAUDE.md`: the worktree, its `node_modules` junction (`cmd /c rmdir` before `git worktree remove`), one e2e run at a time (tell the main lane).
- Patch scripts: the Write tool, then `python -I <file>`. Docs-only PRs still run `tests/` that read `CLAUDE.md`, `AGENTS.md` and the docs: grep the tests for a file you move.
- From M19: the kit's `Attention` action is a link only; answer models forbid extra keys; `mechframe add` on a fresh site needs embeds, then media, then discography. From a worktree vitest, eslint, tsc, pytest and a throwaway Playwright config under `test-results/` (forward slashes, deleted before lint) all work.
- Review bots: Codex reviews on its own; CodeRabbit gives one review an hour, so push once and batch fixes; cubic is out until 18 December.

## 7. IDs

- **Yours:** decisions 0085, 0078, 0079; `kernel_0019`, `embeds_0001`, `discography_0004`.
- **The main lane's:** 0086 to 0089; `comments_0002`, `blog_0002`, `kernel_0018`, `media_0003`. PR numbers from GitHub just before each push.

## 9. Result

2026-12-02, the side lane (worktree `roster-contract-owner-a7eeaa`, branch `claude/community-contract-owner-5461fa`), PR #199, docs only.

- **Two contracts, approved by the owner the same day,** each of twelve questions answered (eight as recommended): `dev plans/contracts/community.md` (channels, 0.1.0) and `community-dms.md` (direct messages, 0.2.0, built second). The site takes community once both are in.
- **The owner widened the first release** beyond the recommendations: plain DMs; threads, presence and typing; @mentions with a picker; edits within 15 minutes; and paid channels, so community **waits for hook 9** (entitlements), which had been planned just before step 5.
- **As recommended:** live delivery by Postgres `LISTEN`/`NOTIFY` inside community, amending SPEC 2's Redis line (decision 0085, written with the build); "Anyone can join" shown as the kernel's sign-up mode; no members' messages in the server copy; the kernel's Moderation queue screen built first, as a kernel PR of its own, by whichever lane is free; VM Website draws the new screens first.
- **Before community's build can start:** hook 9 (the main lane's M4u; its draft contract, `dev plans/contracts/entitlements.md` on `docs/hook-9-entitlements-contract`, names `entitlements.granted(db, user, kind, resource_ids)` for community's list and socket); the Moderation queue screen (the AdminModeration board; either lane, the main lane said, keeping out of `kernel/__init__.py`, `modules.py`, `app.py`, the module schema and `kernel/web/index.ts` unless it's told first); VM Website's boards for threads, online, typing, the picker, editing, the inbox and a conversation (VM Website Dev 36 has the list). The main lane cleared `moderation.FILTER_REASONS` gaining `new_member` and `repeat` for community's own PR, tests first.
- **CodeRabbit on #199** found four gaps in the live rules, all fixed in one push: an edit held leaves other readers' views; a reconnect reads the newest page again rather than `after`; DM typing is dropped under a block; a held DM reaches its author alone.
- **VybeMindz, surveyed read only:** one in-process socket hub with the session token in the address, no backfill, slow mode stored but never enforced, no length or message rate cap, invite-only sign-up, no reports or filters. The contracts lift its shapes and fix those.
- **IDs used:** decision 0085 (named, not yet written); migrations `community_0001` and `community_0002` on community's own branch. 0078, 0079, `kernel_0019`, `embeds_0001` and `discography_0004` are unused.
