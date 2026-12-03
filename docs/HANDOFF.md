# Handoff

Overwritten every session. This one: 2026-12-02, about 13:00 to 21:10 Eastern, Claude Code on the owner's machine, session M4u, the main lane.
- **Landed:** #200, hook 9, entitlements (dec50f2), and #203, media 0.2.3, VM Website's V2 to V5 (44027de). The side lane landed #199 (community's contracts), #202, #204 and #205 (the kernel's Moderation queue and its log) in between.
- **Open:** this handoff's docs PR. The side lane has nothing open and is free.
- **`main`** was 44027de (#203) when this was written. Progress is 85% (53 of 62); step 4 (community) is "next".

## State

- **Hook 9 (#200):** `entitlements.py`'s `GRANTS` and module.json's `grants`; `kernel.require_access`; `entitlements.check`, `granted` and `subject_of`; `GET /api/kernel/access`; `useAccess`. Owners and the named permission's holders pass; the first grant of the modules on wins; a failing source is no grant. No kernel table, migration or permission.
- **media 0.2.3 (#203):** the admin to VM Website's board: a video's preview 14 px above the Title (the poster's own 2 px margin made 16), the video form's fields 8 px above the text and 10 below (the words 1 px up), the lead "Every image and video the site uses.", Only decoration a plain row in an image's panel and the picker. `modules/media/tests/e2e/media.spec.ts` measures each.
- **The kernel's Moderation queue** (the side lane, decision 0078; comments 0.1.4) is on main, measured exact by VM Website against its board. **Community's build** now waits only for VM Website's boards. **Step 2b** has every PR in and waits for the owner's CORS and VM Website's measures.
- **VM Website's queue for us:** **V1**, Replace for a video (a new route: a contract for the owner first: whether title, poster, captions and the YouTube link carry over), and **F5 and F6** on featured's Players (the side lane's next job). Their records: `C:\DEV\VM Website\dev plans\2026-12-02-adminmedia-video-tab-parity.md` and `2026-12-02-board-calls.md`. VM Website takes media 0.2.3 and the kernel when the owner says.

## Next

1. **Main lane:** `dev plans/2026-12-02-next-session-m4v-step-5.md`: land this PR, V1's contract for the owner, then the owner's pick: step 5's contract (payments, shop, downloads), or community's build.
2. **Side lane:** `dev plans/2026-12-02-side-lane-f5-f6-featured.md` (featured's F5 and F6, a patch of its own).

## Open questions for the owner

- **The bucket's CORS at Cloudflare** (decision 0080), then a ~400 MB staging upload.
- **Removing the worktrees** `discography-0-1-0`, `discography-single-from-file-2fee24`, `remote-control-standby-7caa13` (each `node_modules` junction needs `cmd /c rmdir` first), and **the ledger's old assets** (`/_blob/003d8ec2802a8e583d2eb07342fe72f4`, `/_blob/5bfc910419be751b91599098d2c5ffe9`; the classifier refuses the delete).
- **Dates:** whether other modules' dates follow TimeAgo's US order. **Which is next:** step 5, community's build, or VM Website's items.

## Notes

- **IDs:** none used by the main lane this session. **The main lane has** decisions 0086 to 0089; `comments_0002`, `blog_0002`, `kernel_0018` (it follows the side lane's `kernel_0019`, now used), `media_0003`. **The side lane has** 0085, 0079; `discography_0004`, `embeds_0001`.
- **Traps met:**
  - A landing is one chain: fetch, ancestor check, push to main, and only then delete the branches. A `;` after a failed check closed #203.
  - Another lane landing during a CI run costs a merge, a push and a 20-minute rerun: ask it to land nothing until yours is on main.
  - A test's random-uuid order (two grants on one thing) made a contract test fail about half the time: order by something fixed.
  - A margin on an image class carried over to the video poster inside a flex item (so it didn't collapse): measure in a browser before changing CSS.
  - A `( ... ) &` subshell in a background Bash call dies with it; a Python script with quotes and backslashes: Write it, then run it.
- **Still true:** no full local suite before a push; CI's full suite (about 20 minutes) gates landing and Auto-fix doesn't wake on success: ask the owner for "land it".

## Warnings

- Nothing from VybeSite's `dev plans\` or `snapshots\`.
- Never edit `C:\DEV\VM Website`, never type a key for the owner, never create a third-party account, and never apply a site's `railway.ts`. CI's security gates are the owner's to edit.
