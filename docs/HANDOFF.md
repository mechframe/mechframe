# Handoff

Overwritten every session. This one: 2026-12-24, Claude Code on the owner's machine, the main lane, M5h (2026-12-21 to 2026-12-24): sign-in checked on staging, then what the owner's own uploads there found.

- **Landed in M5h:** the main lane's #291 to #299; the side lane's #283, #284, #289 and #290.
- **`main`** is 6016368f (#299), then the docs PR that carries this file. The kernel is `0.1.0-dev.11`. Progress: 57 of 62 steps to v1.0 (91%).
- **Open:** #300 (its head: `gh pr view 300 --json headRefOid --jq .headRefOid`), built and pushed, waiting for VM Website's measure.

## State

- **K2 step 9, outside sign-in, is done:** Google, Discord and GitHub each signed in and connected on staging with the owner's keys. Google and Discord are on there; GitHub's keys were cleared, the owner's call.
- **Step 4, community, is done:** its last two items landed as 0.4.2 and 0.4.3, and staging has them.
- **Uploads, from the owner's tests on staging:**
  - A file over 16 MB goes to the bucket in parts, and what drops is sent again (#291 to #293, decision 0115). A video of about 335 MB went up on 2026-12-23.
  - A volume control for the site's own video player (#295). A song of up to 500 MB, by file, where 60 MB was the limit (#297, decision 0117).
  - **#300,** the owner's "Ask first", then "Carry on" (2026-12-24): a new song or video goes on uploading while other admin pages are used, with a note once it's up or has failed; closing or reloading the tab asks, from any page. Replacing a video, and uploads in Players, still ask first, since leaving stops them. Signing out loses an upload.
- **Also in:** Players' pop-ups to the board (#294); a worker claims only as many jobs as it asked for (#296); a guest's mails open their own order (#298, SP14); a release's id on its card and page (#299, SP15).
- **VM Website** has `main` at 426a34ea deployed (kernel `dev.11`, to #294). It takes #295 to #300 in one go, on the owner's word: migrations `discography_0004` and `shop_0002`.

## Next

**Main lane** (`dev plans/2026-12-24-next-session-m5i-land-uploads-stripe.md`): land #300 on VM Website's measure; its take, on the owner's word; the owner's upload test, and VM Website's measure of its states; Stripe on staging. The freeze needs only the owner's word.

**Side lane** (`dev plans/2026-12-24-side-lane-m36-small-faults.md`): the date fields' icon in dark themes (KS14), the template's keep-alive, Pillow 13.1 once it's out, then the owner's pick.

## Open questions for the owner

- **The silent video:** the file has sound. When you right-click the site's tab, does it say "Unmute site"? If so, Chrome muted the site.
- **The freeze** (decision 0091), on your word. Stripe's test order is for the launch, not the freeze.
- **The public bucket's address** before launch: Cloudflare's r2.dev address or a custom domain.
- **Downloads' Add a file** doesn't ask before the tab closes during an upload, as Media and Music will.
- **PY14 and PY15** (Connect Stripe's window), **V8** (Media's search hint): the side lane's prompt has them.
- **Whether the staging sign-in steps** in this public repo should move to `docs/private/`.
- **A cloud session for one MechFrame job** (asked 2026-12-16): the rules in `C:\DEV` would need writing into the repo first.
- **`CLAUDE.md`** is 171 lines, over the workspace's 150: lean it, or not now.

## Notes

- **IDs:**
  - **Main lane:** decisions 0091 (the freeze's) and 0118 to 0120; migrations `kernel_0025`, `shop_0003`, `discography_0005`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`. M5h used 0115 to 0117, `kernel_0023`, `discography_0004` and `shop_0002`.
  - **Side lane:** decisions 0109 and 0110; migrations `community_0005`, `embeds_0001`, `kernel_0020`, `kernel_0024`. M35 used none.
  - **Kernel builds:** `dev.10` (#291), `dev.11` (#293); the next is `dev.12`.
- **Pillow** (decision 0116): pip-audit lets CVE-2026-137940 pass until 2027-01-15, with the owner's yes. When 13.1 ships (planned for 2027-01-02), raise the floor and remove the entry.
- **Traps met in M5h:**
  - React Router asks only the last blocker registered: one leave guard per page.
  - CI's fonts are wider than this PC's: a question that changes its words holds the room of the longest.
  - A second rule for a taken CSS class changes its other users: search the name first.
  - After a route change the old page stays drawn until the next one's code loads: a test waits for it to go.
  - A one-column grid needs `minmax(0, 1fr)`, or a long file name widens the page at 320 px.
  - A busy PC makes the local server take seconds for a small answer: read the trace before calling a browser test broken.
  - A test that replaces a file waits for the Replace button, not for the new name: the page settles after.
  - Lint reads "#300" in a TypeScript string as a color.
- **Still true:** no full local suite before a push; CI's full suite gates landing (25 to 38 minutes), and Auto-fix doesn't wake on success: ask the owner to say "land".

## Warnings

- Nothing from VybeSite's `dev plans\` or `snapshots\`.
- Never edit `C:\DEV\VM Website`, never type a key for the owner, never create a third-party account, and never apply a site's `railway.ts`. CI's security gates are the owner's to edit.
- No suite calls Stripe or a real OAuth provider: the harness's fakes.
