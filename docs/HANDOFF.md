# Handoff

Overwritten every session. This one: 2026-12-02, about 10:00 to 13:00 Eastern, Claude Code on the owner's machine, session M4t, the main lane.
- **Landed:** #196, media 0.2.1 (`useVideo`; 9c094ac), and #197, the e2e bucket with media 0.2.2 (894fa5e). Both are Step 2b's last PRs.
- **Open:** nothing of the main lane's but this handoff's docs PR (`docs/m4t-handoff`). The side lane has no PR yet.
- **`main`** was 894fa5e (#197) when this was written.

## State

- **media 0.2.1, `useVideo` (#196):** `useVideo(video, { onPlay })` in `public.ts`, the logic of an uploaded video for a site to draw its own player around: `videoRef` and `stageRef`, the `<video>`'s `props` (poster, `crossOrigin="anonymous"`, a captions `<track>`), `state`, `toggle`, `pause`, `position_ms`, `duration_ms`, `seek`, `seekProps` (audio-player's words and keys, copied), `captions`, `captionsOn`, `cue` (tags removed), `muted`, full screen and `onPlay` for `useExclusive`.
  - After CodeRabbit: given `null` it pauses the element and lets its file go; captions are `showing` in a full screen of the video alone (no `stageRef`, or an iPhone's), `hidden` otherwise.
  - The contract's "Changes after approval" has the names as built. A site destructures the controls: `react-hooks/refs` reads `controls.videoRef` as a ref read in render.
- **The e2e bucket (#197):**
  - `harness.e2e` starts moto's `ThreadedMotoServer` (`moto[server]`, re-pinned) with a private and a public bucket. The kernel's CSP allows connect, images and media only from an https origin or the page's own, and moto is http, so `BucketDoor` hands `/e2e-private/` and `/e2e-public/` on to it at the site's address. The bucket's CORS (the owner's step) is not exercised.
  - **Specs:** an image and a video uploaded on Media (the poster and file load, the video plays); Add video and Add track on Players; `/featured.html` playing the video through `useVideo`. Each checks the CSP refused nothing and axe finds nothing. Helpers `recordWebm`, `drawPng`, `silentWav` are in `kernel/tests/e2e/support.ts`; `tests/test_e2e_bucket.py` covers the door.
  - **media 0.2.2:** the Video tab's tiles are named "3:12 file.webm No captions, Title": axe's `label-content-name-mismatch` found the old name in a browser.
- **Step 2b has every PR in** (#178, #179, #183, #186, #187, #188, #192, #196, #197). It closes when the owner sets the bucket's CORS and uploads a video on staging and VM Website measures the states (the contract's §7 Live). Progress is 83% (52 of 62).
- **The side lane's M20** (community's contract, for the owner) is under way in its worktree with no PR. M19 (#193, discography 0.1.8) landed earlier.

## Next

1. **Main lane:** `dev plans/2026-12-02-next-session-m4u-entitlements.md`: land this PR, ask VM Website's Dev 36 what it found, then the owner's pick: hook 9 (entitlements) toward step 5, or community's build once its contract is approved.
2. **Side lane:** its M20 prompt stands (`dev plans/2026-12-02-side-lane-m20-community-contract.md`); it is mid-job, so no new one was written.
3. **VM Website** (Dev 36) has the numbers of #196 and #197 and takes media 0.2.x, the Players changes and the e2e results.

## Open questions for the owner

- **The bucket's CORS at Cloudflare** (decision 0080) before the first real video upload, as the contract's §2 A gives it, then a ~400 MB upload on staging.
- **Removing the worktrees** `discography-0-1-0`, `discography-single-from-file-2fee24` and `remote-control-standby-7caa13` (each `node_modules` junction needs `cmd /c rmdir` first).
- **Dates:** whether other modules' dates follow TimeAgo's US order. **Which is next** after Step 2b: hook 9, community's build, or VM Website's items.

## Notes

- **IDs:** none used this session. **The main lane has** decisions 0086 to 0089; `comments_0002`, `blog_0002`, `kernel_0018`, `media_0003`. **The side lane has** 0085, 0078, 0079; `discography_0004`, `kernel_0019`, `embeds_0001`.
- **Review bots:** Codex and CodeRabbit each found real things in #196 and #197 (a taken-away video still playing, native captions in a bare full screen, a 1-in-360 fixture collision); cubic is out until 18 December.
- **Traps met:**
  - **A plain-http bucket is refused by the CSP** (https origins or the page's own only): reach it at the site's address.
  - **moto** answers an anonymous GET of the public bucket only with a policy, and an anonymous HEAD 403 even then. A WebM recorded with MediaRecorder names no length; media's `measure` reads it to the end.
  - **Media keeps one image for the same bytes:** a spec that looks for its own file name needs bytes of its own (256 random pixels).
  - **A button's name holds its visible words in order** (WCAG 2.5.3), with the space a flex column doesn't draw; found only in a browser.
  - **The Bash tool turns `\\` into `\` in a heredoc:** a template-literal regex lost its backslashes; use the Edit tool.
  - **I waited for CI with a background `gh run list` loop**, which the app's rule forbids: ask the owner for "land it" instead.
- **Still true:** the full Python suite takes 20 to 30 minutes and the whole e2e suite about 10; no full local suite before a push (the owner).

## Warnings

- Nothing from VybeSite's `dev plans\` or `snapshots\`.
- Never edit `C:\DEV\VM Website`, never type a key for the owner, never create a third-party account, and never apply a site's `railway.ts`. CI's security gates are the owner's to edit.
