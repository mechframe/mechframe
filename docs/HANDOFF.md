# Handoff

Overwritten every session. This one: 2026-12-02, about 13:00 to 17:15 Eastern, Claude Code on the owner's machine, session M4u, the main lane.
- **Landed:** #200, hook 9, entitlements (dec50f2; decision 0052's item 12), after the side lane's #199 (community's two contracts, approved).
- **Open:** this handoff's docs PR (`docs/m4u-handoff`, #201). The side lane has no PR yet: its Moderation queue screen is under way in its worktree.
- **`main`** was dec50f2 (#200) when this was written. Progress is 85% (53 of 62); only hook 10, profile tabs, waits (wave 2b).

## State

- **Hook 9 (#200):** `entitlements.py`'s `GRANTS` (a tuple of `entitlements.Source`, one per kind) and module.json's `grants`; `kernel.require_access(kind, param=, permission=)` on a route; `entitlements.check`, `granted` and `subject_of` in code; `GET /api/kernel/access` (public, 60 a minute, never cached); the web's `useAccess`. Owners and the named permission's holders pass every lock, the first grant of the modules on wins, a kind nobody opens is denied, a source that fails is no grant, and an address counts only once confirmed. No kernel table, migration or permission. The probe fills it (`probe.thing`); the template has `grants: []` and an empty `entitlements.py`.
- **Checks:** unit 53 (and 1 for the probe's erase), contract 17 (HTTP only), Vitest 8, schema 9; 26 mutants, each caught. Local: 953 Python tests (targeted), 1417 Vitest. CodeRabbit's four findings were fixed in dec50f2; Codex found nothing.
- **Community** waits for the kernel's Moderation queue screen (the side lane's `dev plans/contracts/moderation-queue.md`, with comments 0.1.4) and VM Website's boards; hook 9 is no longer in its way. **Step 2b** has every PR in and waits for the owner's CORS and VM Website's measures.

## Next

1. **Main lane:** `dev plans/2026-12-02-next-session-m4v-step-5.md`: land this PR, then VM Website's V1 to V3 on media's Video tab (Dev 36's measures arrived at the close: V2 and V3 are CSS fixes, V1 a Replace for a video that needs a contract change), then the owner's pick: step 5's contract (payments, shop, downloads; `downloads` is hook 9's first user), community's build, or VM Website's items.
2. **Side lane:** it is mid-job (the Moderation queue screen), so no new prompt was written; M20's prompt moved to `dev plans/done/` with its Result.
3. **VM Website** (Dev 36) has #196, #197 and #200's numbers and was told its V1 to V3 are queued (its record: `C:\DEV\VM Website\dev plans\2026-12-02-adminmedia-video-tab-parity.md`); hook 9 needs nothing of it unless a page locks something.

## Open questions for the owner

- **The bucket's CORS at Cloudflare** (decision 0080) before the first real video upload, then a ~400 MB staging upload.
- **Removing the worktrees** `discography-0-1-0`, `discography-single-from-file-2fee24` and `remote-control-standby-7caa13` (each `node_modules` junction needs `cmd /c rmdir` first), and **the ledger's old assets** (`/_blob/003d8ec2802a8e583d2eb07342fe72f4` and the one this republish replaced).
- **Dates:** whether other modules' dates follow TimeAgo's US order. **Which is next:** step 5, community's build, or VM Website's items.

## Notes

- **IDs:** none used this session (hook 9 needed no decision of its own, no migration). **The main lane has** decisions 0086 to 0089; `comments_0002`, `blog_0002`, `kernel_0018`, `media_0003`. **The side lane has** 0085, 0078, 0079; `discography_0004`, `kernel_0019`, `embeds_0001`.
- **Traps met:**
  - A `( ... ) &` subshell inside a background Bash call dies with it: one `run_in_background` call each.
  - A Python script with quotes and backslashes in a Bash heredoc broke: Write it, then run it.
  - `npm run api:types` rewrites every module's `web/schema.ts` with line endings only: `git checkout --` them.
  - A test that installs a process-wide registry must put back the one that stood before (CodeRabbit on #200); `refs` and `search` tests still install an empty one.
  - A mutant that survives is a missing test: two did (the order `install` asks in, and the person in `useAccess`'s query key).
- **Still true:** no full local suite before a push; CI's full suite (about 20 minutes) gates landing and Auto-fix doesn't wake on success: ask the owner for "land it".

## Warnings

- Nothing from VybeSite's `dev plans\` or `snapshots\`.
- Never edit `C:\DEV\VM Website`, never type a key for the owner, never create a third-party account, and never apply a site's `railway.ts`. CI's security gates are the owner's to edit.
