# Handoff

Overwritten every session. This one: 2026-12-25, Claude Code on the owner's machine, the main lane, M5i: the last of step 2b's uploads landed, and the side lane's M36 beside it.

- **Landed in M5i:** the main lane's #300 (ec326bcd) and #304 (c6c2bf70), each on VM Website's measure; the side lane's #303 (1923e765), #306 (ea71921e) and #305 (fa4524ae).
- **`main`** is fa4524ae (#305), then the PR that carries this file: these documents and one browser test. The kernel is `0.1.0-dev.11`. Progress: 57 of 62 steps to v1.0 (91%).
- **Open:** nothing but that PR.

## State

- **Step 2b's code is all in;** it closes on the owner's upload test (below).
  - **#300:** a new song or video goes on uploading while other admin pages are used in the same tab, with a note once it's up or has failed; closing or reloading the tab asks. Replacing a video, and uploads in Players, still ask first. Signing out loses an upload.
  - **#304, media 0.2.14,** from VM Website's measure of #300: a captions file's long name breaks where it must (UP6), and takes a line of its own, its two buttons under it, where it can't stand beside them (UP8); an image that fails once its page is left is named in its note (UP7); the Poster row's buttons go under the poster where the wider one can't fit beside it.
- **The side lane's M36:** the date fields' calendar icon in dark themes (#303, KS14: a theme whose fields are dark names its scheme, `ext.color-scheme`); a worker test that counted other tests' jobs (#306); the kit's note breaks a word wider than itself and keeps its Close inside (#305, KS15). The template's keep-alive was read and left as it is.
- **VM Website:** staging (https://vybesite.com) runs its take of `main` at ec326bcd, #295 to #300: on 2026-12-25 at 2:05 pm Eastern it served the build VM Website's handoff names, and its health read ok with kernel `dev.11`. #303 to #305 wait for the owner's word there: media's web and the kernel's `kit.css`, no migration, no new variable.

## Next

**Main lane** (`dev plans/2026-12-25-next-session-m5j-upload-test-stripe.md`): the owner's upload test on staging, then VM Website's measure of its states, which closes step 2b; Stripe on staging; the freeze, on the owner's word.

**Side lane** (`dev plans/2026-12-25-side-lane-m37-empty-note.md`): KS16, a failure's note with no words; Pillow 13.1 once it's out; then the owner's pick.

## Open questions for the owner

- **The upload test on staging** is yours to run: its steps are in the main lane's prompt, section 4.
- **KS16** is placed with the side lane. Say if the main lane should take it while it waits on the test and Stripe.
- **The silent video:** the file has sound. When you right-click the site's tab, does it say "Unmute site"? If so, Chrome muted the site.
- **The freeze** (decision 0091), on your word. Stripe's test order is for the launch, not the freeze.
- **The public bucket's address** before launch: Cloudflare's r2.dev address or a custom domain.
- **Downloads' Add a file** doesn't ask before the tab closes during an upload, as Media and Music do.
- **PY14 and PY15** (Connect Stripe's window), **V8** (Media's search hint): the side lane's prompt has them.
- **Whether the staging sign-in steps** in this public repo should move to `docs/private/`.
- **A cloud session for one MechFrame job** (asked 2026-12-16): the rules in `C:\DEV` would need writing into the repo first.
- **`CLAUDE.md`** is 172 lines, over the workspace's 150: lean it, or not now.

## Notes

- **IDs:**
  - **Main lane:** decisions 0091 (the freeze's) and 0118 to 0120; migrations `kernel_0025`, `shop_0003`, `discography_0005`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`. M5i used none.
  - **Side lane:** decisions 0109 and 0110; migrations `community_0005`, `embeds_0001`, `kernel_0020`, `kernel_0024`. M36 used none.
  - **Kernel builds:** the next is `dev.12`.
- **Pillow** (decision 0116): pip-audit lets CVE-2026-137940 pass until 2027-01-15, with the owner's yes. When 13.1 ships (planned for 2027-01-02), raise the floor and remove the entry.
- **Traps met in M5i:**
  - VM Website's sessions hold another session's message until the owner lets it through. Tell the owner in the same turn as a measure ask: the first one waited 8.5 hours.
  - VM Website measures a commit in this checkout before it's pushed, so a measure can run while a push waits for another landing.
  - A width check at 320 px that passes here can fail in CI's wider font. A layout test works out from the parts' own widths whether a thing fits, holds the layout to that, and pins a few cases.
  - A push during a CI run cancels it. A review bot's small note on a green, measured head goes in the next PR, and the PR says so.
  - Between lanes, the PR that's green first lands after telling the other; the second merges `main`, runs its set and pushes once.
  - `media.spec.ts`, `media.css` and the changelogs are CRLF in the working copy: a scripted replace reads them as LF and writes them back as they were.
- **Still true:** no full local suite before a push; CI's full suite gates landing (25 to 37 minutes). Auto-fix doesn't wake on success: one background `gh pr checks <n> --watch` does.

## Warnings

- Nothing from VybeSite's `dev plans\` or `snapshots\`.
- Never edit `C:\DEV\VM Website`, never type a key for the owner, never create a third-party account, and never apply a site's `railway.ts`. CI's security gates are the owner's to edit.
- No suite calls Stripe or a real OAuth provider: the harness's fakes.
