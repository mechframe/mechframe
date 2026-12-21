# Handoff

Overwritten every session. This one: 2026-12-19, Claude Code on the owner's machine, the main lane: both lanes closed (M5f and M33), and both next prompts written. Its sign-in lines are brought up to 2026-12-20, the owner's answers; this session's close rewrites it.

- **Landed since M5e's close:** the main lane's #265, #266, #270 to #272 and #275; the side lane's #267 to #269, #273 and #274, with docs #276 and #277. No other PR is open and nothing is half-done.
- **`main`** was 029a37dc (#277) at M5f's close; since then #279 to #282 and #285 to #287 have landed. The kernel is `0.1.0-dev.9` since #280, #285 and #287 (Discord, GitHub, and Discord's button in its Blurple). Progress: 55 of 62 steps to v1.0 (88%).

## State

- **The sign-in pages are VM Website's Auth board** (#265, with PF4's admin menu order), to `dev plans/contracts/signin-pages.md`, approved as recommended (#266):
  - a site's own mark, art, words and footer, `defineSite`'s `signIn` (#270, decision 0103);
  - a Name, the news box and Send it again at sign-up (#271, decision 0104; campaigns 0.1.3);
  - Continue with Google on Sign in and Create an account, Connected accounts on `/account`, and a refused browser sent back to Sign in (#272, decision 0111).
  - VM Website measured #270 to #272 clean before they landed.
- **Settings › Sign-in** (#275): the owner's page for a provider's keys, built like Settings › AI's key card (no board draws it). It shows the redirect address to register, and names the host's client id when the host's pair is in use.
- **K2 step 9 has left** Google, Discord (#280) and GitHub (#285) on staging with the owner's keys. Apple and Microsoft are set aside by the owner until they ask (decision 0114; `dev plans/contracts/k2-oauth.md`, item 13).
- **The side lane, M33:**
  - community 0.4.1 (#267);
  - the kit's notes over a site's header, at z-index 1000 (#268);
  - a new site's CI starts its own Postgres and refuses a date in the visitor's order (#269);
  - shop 0.1.6, VM Website's SP10 to SP12 (#273);
  - shop 0.1.7 and payments 0.1.6, SP13: Stripe's Back link ends the checkout and gives its stock back (#274). The held-stock words stay as the owner wrote them (#277).
- **VM Website** has deployed `main` at 071f9345 (its b9112eb), all but social: kernel `dev.6`, community 0.4.1, campaigns 0.1.3, shop 0.1.6.
  - Not taken: #274 and #275.
  - Google sign-in is off there, and it has no mail, Stripe or products yet.
  - Its measure found CM39 and KS10, which were on the site before the take too: read its `docs/HANDOFF.md` before acting on either.
- **Step 2b** waits for the owner's CORS and VM Website's measures. **The v1.0 gate's** answers stand; the freeze is the owner's word.

## Next

**Main lane** (`dev plans/2026-12-19-next-session-m5g-google-staging.md`):

1. **Google, Discord and GitHub on staging, with the owner:** for each, the steps for its app and its redirect address. The owner types the keys, as host variables now or on Settings › Sign-in once VM Website takes #275. Then a real sign-in, which VM Website checks.
2. **No provider is next:** Apple and Microsoft are set aside until the owner asks (decision 0114).

**Side lane** (`dev plans/2026-12-19-side-lane-m34-owner-picks.md`): the owner picks from M33's leftovers and `request_news`'s race.

## Open questions for the owner

- **Answered 2026-12-20:** roster's "Invite an artist" is dropped (staff invite from People › Invites, then link on Members); Discord and GitHub were built, and Apple and Microsoft are set aside (decision 0114).
- **`request_news`** (campaigns) has the race #272 fixed in `subscribe_proven`: an address set aside meanwhile still gets a row. It was there before.
- **The freeze** (decision 0091), on your word. **Stripe:** test keys and the webhook on staging, before the launch. **The bucket's CORS at Cloudflare** (decision 0080), then a ~400 MB staging upload.
- **Guest erasure (#219), to confirm:** a guest's checkout pending at erasure keeps the buyer's details once paid.
- **Wording:** Roles' words for `community.channel.manage` don't mention pins; shop's prices follow the reader's browser; two Vibrant Mindz phrases are drawn in every theme (#218).
- **A cloud session for one MechFrame job** (the side lane asked, 2026-12-16): the rules in `C:\DEV` would need writing into the repo first.
- **Clean-up:** three old worktrees (`discography-0-1-0`, `remote-control-standby-7caa13`, `roster-contract-owner-a7eeaa`; `cmd /c rmdir` each `node_modules` junction first) and the ledger's old assets.
- **`CLAUDE.md`** is 170 lines, over the workspace's 150: lean it, or not now.

## Notes

- **IDs:**
  - **Main lane:** decisions 0091 (the freeze's) and 0112 to 0114; migrations `kernel_0023`, `shop_0002`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`. M5f used 0103, 0104 and 0111, and no migration.
  - **Side lane:** decisions 0109 and 0110; migrations `community_0005`, `discography_0004`, `embeds_0001`, `kernel_0020`, `kernel_0024`. M33 used none.
- **Traps met:**
  - pytest given an empty path list runs the whole suite, and a glob that matches nothing runs none ("no tests ran"): check a computed list with `--collect-only -q` first.
  - `npm run api:check` fails on line endings alone in some modules' `schema.ts`: compare with `tr -d '\r'` before believing it.
  - A settings card that reads its list again after a save can lose a draft and draw a failed read as the save's: set the query from the save's own answer (`setQueryData`), and keep a draft through a read that brings nothing new (#275).
  - CodeRabbit's quota runs out mid-PR ("skipping"), and it saves "learnings" under the owner's name (app.coderabbit.ai/learnings).
  - **M33's** (its Result, `dev plans/done/2026-12-17-side-lane-m33-small-faults.md`): esquery's `:has(> A > B)` matches nothing, with no error; run each new test alone, and see a regression test fail against the commit that had the bug; Stripe may end a session at its deadline before its notice arrives, and then refuses to expire it.
- **Still true:** no full local suite before a push; CI's full suite gates landing (about 20 to 35 minutes), and Auto-fix doesn't wake on success: ask the owner to say "land".

## Warnings

- Nothing from VybeSite's `dev plans\` or `snapshots\`.
- Never edit `C:\DEV\VM Website`, never type a key for the owner, never create a third-party account, and never apply a site's `railway.ts`. CI's security gates are the owner's to edit.
- No suite calls Stripe or a real OAuth provider: the harness's fakes.
