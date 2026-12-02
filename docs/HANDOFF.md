# Handoff

Overwritten every session. This one: 2026-12-01 about 09:00 to 2026-12-02 about 09:00 Eastern, Claude Code on the owner's machine, session M4s, the main lane.
- **Landed:** #192, featured 0.2.1 (ddd7dee; decision 0084). #188, #189 and comments 0.1.2 and 0.1.3 (#190, #191) were on `main` when the session started.
- **Open:** this handoff, and the side lane's #193 (discography 0.1.8, Link it), green and its own to land.
- **`main`** is ddd7dee, the head of #192, unless #193 landed since.

## State

- **featured 0.2.1 (#192, decision 0084):**
  - **The picker's uploads.** Add track and Add video draw the `refs.upload` entries of the type they add ("Upload a track", "Upload a video"), for a person holding the entry's permission and `featured.placement.manage`. A row per file, one file at a time: its percent and Cancel (off once every byte is in), then the thing made added to the list, its words from the entry's `readiness` until that answers null. **Players holds the uploads**, so closing the picker stops nothing; leaving the page asks first ("A file is still going up"). What lands while a save is on its way stays a change for the next save, and a save re-reads the player.
  - **Kinds on items** (`featured_0003`): `RefIn.kind`, `RefShown.kind`. A `ref` that leaves `kind` out keeps the placement's own, while the player still has it.
  - **`USES`** (`refs.py`): one use for each player that holds an item, whatever its dates, so Media's "Used in" and its held delete answer for Players.
  - **VM Website's Players F1, F2 and F4:** the strip at 16px, the head's lines at the font's own line, the settings' foot right under the Dashboard row (the kit's admin look pads a switch row below too). F3 was the board's.
  - `modules/featured/tests/e2e/boards.spec.ts` measures them, with featured's reads answered by stand-ins (the harness's test app names no players).
- **comments 0.1.3 (#191)** closed Step 3: VM Website Dev 36 measured E2 and E3 exact. **Progress:** v1.0 is at 83% (52 of 62). Step 2b has media 0.2.1 and the e2e bucket left.
- **The side lane's Result** (M19, #193, discography 0.1.8 "Link it"; contract `dev plans/contracts/discography-link-it.md`, approved 2026-12-01; its §9 in `dev plans/2026-11-30-side-lane-m19-link-it.md`): a credited name, not each credit, links to a roster member through hook 11 (`roster.profile`), with no migration and no kernel, SPEC or roster change. Public credits gain `path`; the Credits board gets the note's "Link it" and a member search; a listener on `roster.profile.deleted` unlinks; `discography.public.link_member` is for a site's seed. It's merged with `main` and runs its checks before landing. A linked release doesn't show on the member's page by itself (the owner's choice; the alternatives are a hook 11 amendment or hook 10).
- **Suites:** CI took 20 minutes for the Python job, 2.5 for web and 6 for the end-to-end run. Review bots: Codex reviews each PR by itself; CodeRabbit's included allowance is one review an hour, so push once and batch fixes; cubic is out until 18 December.

## Next

1. **Main lane:** `dev plans/2026-12-02-next-session-m4t-media-player.md`: media 0.2.1 (`useVideo`), then the e2e bucket PR.
2. **Side lane:** `dev plans/2026-12-02-side-lane-m20-community-contract.md`: community's contract, for the owner, after #193.
3. **VM Website** (Dev 36) takes media 0.2.0, discography 0.1.7 and 0.1.8, blog 0.1.10, roster 0.1.3 and featured 0.2.1 together, and measures Media's Video tab and Players. Tell it when #193 and the next PRs land.

## Open questions for the owner

- **The bucket's CORS at Cloudflare** (decision 0080) before the first real video upload: R2 › the public bucket › Settings › CORS policy, as the contract's §2 A gives it, with each site address that uploads.
- **Removing the worktrees** `discography-0-1-0`, `roster-contract-owner-a7eeaa` and `discography-single-from-file-2fee24` (each `node_modules` junction needs `cmd /c rmdir` first).
- **Dates:** whether other modules' dates follow TimeAgo's US order.
- **The side lane's next job:** community's contract (recommended), or the entitlements hook, which wait until just before Step 5.

## Notes

- **IDs:** decision 0084 is used. **The main lane has** 0086 to 0089; `comments_0002`, `blog_0002`, `kernel_0018`, `media_0003`. **The side lane has** 0085, 0078 and 0079; `discography_0004`, `kernel_0019`, `embeds_0001`. `featured_0003` is used.
- **Traps met:**
  - **Another session switched the main checkout's branch** under uncommitted work (Dev 61, for step 3's docs). Both branches were at one commit, so nothing was lost. Anything outside the main lane's job goes in a worktree.
  - **An `aria-label` must hold its visible words** (WCAG 2.5.3): "Added" with the name "Catalyst is in the list" failed axe's `label-content-name-mismatch`, only once a spec opened the picker.
  - **A fake module in a Vitest test** (`defineModule`) may only give types of its own id: `refs.upload`'s `probe.track`, not `discography.track`.
  - **A test double must answer what a real server would after a save:** the saved list, not the old one, now that a save re-reads the player.
  - **From the side lane:** the kit's `Attention` action is a link only (open a dialog from a note with a query); answer models forbid extra keys, so strip internal fields from admin lists; `mechframe add` on a fresh site needs embeds, then media, then discography.
  - **Cross-session messages cross.** The side lane said it would land #193 first while #192 was already on `main`: say the head you mean.
- **Still true:** the full Python suite takes about 30 minutes and the whole e2e suite about 10; write patch scripts with the Write tool and run them with `python -I`.

## Warnings

- Nothing from VybeSite's `dev plans\` or `snapshots\`.
- Never edit `C:\DEV\VM Website`, never type a key for the owner, never create a third-party account, and never apply a site's `railway.ts`. CI's security gates are the owner's to edit.
