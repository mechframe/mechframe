# Handoff

Overwritten every session. This one: 2026-12-11, Claude Code on the owner's machine, session M5d, the main lane. It built VM Website's DA16 with the account pages' parity and landed it on VM Website's measure (#246).
- **Landed this session:** #246 (DA16 and the account-page parity, decision 0098) at 042c1b0d by fast-forward, 2026-12-11 21:39 Eastern (02:39 UTC on the 12th). The side lane's #242 (decision 0097) at 15921592 and #245 (decision 0079, downloads 0.1.5) at 7a6e0fbc, with the owner's OK.
- **`main`** (2026-12-12) is 2bb78a75: M5d's docs PR, then the side lane's #247, #249 and #250 (decision 0102). The kernel is `0.1.0-dev.1`. Progress: 54 of 62 steps to v1.0 (87%).

## State

- **DA16 is in** (#246, decision 0098): `defineSite({ accountPages: [{ to, label }] })` puts a site's own member pages in the account's pills, after the kernel's four. Each entry must be a plain path under `/account/` that is one of the site's own member routes, never the kernel's; `siteModule` refuses anything else when it's checked. The pills match case by case, as the routes do. SPEC 8 and `kernel/web/README.md` say so.
- **The account pages are drawn to VM Website's boards**, measured by VM Website at 1440 and 390 (its record: `C:\DEV\VM Website\dev plans\2026-12-11-premerge-kernel-246.md`).
  - AC1, AC3, AC4: the page's width, the space above and below, the cards' padding.
  - AC7: On and Now as neutral pills, the tone only in the dot. Now is drawn in the kit's new `accent` tone.
  - AC10, AC13: the dialogs' fields.
  - AC11: the dialogs' width.
  - AC14: a card ends at its head when only dialogs follow it.
  - AC15: one text per line.
  - The step-up: on the site, "Confirm it's you" takes the site's look itself (`Dialog`'s new `className`).
  - `kernel/tests/e2e/account-boards.spec.ts` measures each row at both widths. Axe stands in for the contrast gate, which can't sign in.
- **Review:** CodeRabbit found 3 (a `//` address, a case-blind pill, dot segments), each fixed test-first. Codex found nothing. One CI end-to-end run failed when Microsoft's apt mirror returned 403 to the browser install. It was a one-off, and the re-run passed.
- **The side lane** (session 84, worktree `discography-single-from-file-2fee24`) finished the owner's four kernel asks; the owner picks its next job (`dev plans/2026-12-12-side-lane-m31-owner-picks.md`):
  - part 1: #245, `auth.user.verified` v2 `{user_id, email}`, decision 0079, in;
  - part 2: #247, `jobs.oldest`, decision 0100, downloads 0.1.6, in;
  - part 3: #249, `kernel.session_live`, decision 0101, community 0.2.2, in;
  - part 4: #250, the kernel's dev builds, decision 0102, in: `0.1.0-dev.1` holds DA16 too. Each kernel contract change steps the build; `kernel.people` made it `0.1.0-dev.2` (#252, decision 0105), and invites make it `0.1.0-dev.3`.
- **Step 2b** waits for the owner's CORS and VM Website's measures. **K2 step 9's web** can start: VM Website's sign-in boards are ready (Next, 3). **The v1.0 gate's** answers stand; the freeze is the owner's word.

## Next

1. **K2 step 10's invites**, to the contract approved 2026-12-12 (`dev plans/contracts/k2-invites-and-keys.md`, part A). API keys wait for the first thing that needs one. Roster's "Invite an artist" waits on invites. `test_every_step_up_action_is_marked`'s 3 API-key cases wait on the keys.
2. Fold in the side lane's results. Republish the ledger after each step change.
3. K2 step 9's web (Google sign-in, Connected accounts): VM Website's boards are ready (2026-12-12). Every state, the words and six asks are in `C:\DEV\VM Website\dev plans\2026-12-12-k2-signin-boards.md`; the boards are `design/site/Auth.dc.html` and `Account.dc.html` at 65561bc. Read first, never edit there.
   - **The sign-in pages to VM Website's boards,** a PR of its own, also the owner's picks (2026-12-12; `C:\DEV\VM Website\dev plans\2026-12-12-ask-signin-invites.md`, part 2): the frame's look (SI1 to SI11, SI21; SI2 is a slip, the page 80px in at 1440 where the site's are 40), a site's own mark, art, words and footer, and a Name field and a news box on Create an account, which go past `{email, password}` and need a contract first. Which values become every site's default is ours to say.
   - KS1, Google on `/sign-up` too, goes past `dev plans/contracts/k2-oauth.md`, which names the sign-in page only: it's relayed as the owner's pick, so confirm it with the owner and write it in the contract.
   - KS2, a page instead of JSON when a browser meets a refusal at `/oauth/{provider}/start` or `/callback`, changes the backend.
   - KS3, on to `/account` after `?link=google`; KS4, the toast; KS5, no Connect before the email is confirmed; KS8, Google's own G and its fixed colours.

## Open questions for the owner

- **The freeze** (decision 0091), on your word. **Google on staging:** your app's keys once step 9's web is in.
- **Guest erasure (#219), to confirm:** a guest's checkout pending at erasure keeps the buyer's details once paid.
- **Stripe:** test keys and the webhook on staging, before the launch. **The bucket's CORS at Cloudflare** (decision 0080), then a ~400 MB staging upload.
- **Clean-up:** old worktrees (`cmd /c rmdir` each `node_modules` junction first) and the ledger's old assets.
- **Wording:** other modules' dates in TimeAgo's US order; a video's captions "Replace" as "Replace captions"; two Vibrant Mindz phrases drawn in every theme (#218).

## Notes

- **IDs:**
  - **Main lane:** used 0098. It has 0091 (the freeze's), 0099, 0103 and 0104; migrations `kernel_0022`, `kernel_0023`, `shop_0002`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`.
  - **Side lane:** used 0079 (#245) and 0100 to 0102 (parts 2 to 4). It has 0105 and 0106; migrations `community_0003`, `discography_0004`, `embeds_0001`, `kernel_0020`, `kernel_0024`.
- **Traps met:**
  - A modal `<dialog>`'s user-agent `max-width` (100% − 6px − 2em) beats a width rule: set `max-width: none`.
  - The step-up dialog mounts at the app's root, outside `.mf-site-look`: a look's rules must name the dialog itself (`:is(.mf-site-look .mf-dialog, .mf-dialog.mf-site-look)`).
  - A card that draws its dialog inside it loses `:last-child` while the dialog is open: `:not(:has(~ :not(dialog)))`.
  - `getByText("Now")` also matched "open right now": pass `{ exact: true }`.
  - `exactOptionalPropertyTypes` refuses an explicit `undefined` prop: spread it in only when set.
  - Through `npx.cmd`, a `|` in `-g` or `-t` reaches cmd as a pipe: use a pattern without one.
  - `api:check` fails locally on CRLF copies of the module schemas, though their content matches. Only the kernel's schema is pinned to LF in `.gitattributes`; CI on Linux is unaffected.
- **Still true:** no full local suite before a push; CI's full suite gates landing, and Auto-fix doesn't wake on success.

## Warnings

- Nothing from VybeSite's `dev plans\` or `snapshots\`.
- Never edit `C:\DEV\VM Website`, never type a key for the owner, never create a third-party account, and never apply a site's `railway.ts`. CI's security gates are the owner's to edit.
- No suite calls Stripe or a real OAuth provider: the harness's fakes.
