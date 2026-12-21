# Handoff

Overwritten every session. This one: 2026-12-21, Claude Code on the owner's machine, the main lane, M5g (2026-12-19 to 2026-12-21): K2 step 9's providers built, the owner's calls recorded, and both next prompts written.

- **Landed in M5g:** the main lane's #280 (sign in with Discord, decision 0112), #285 (GitHub, 0113), #286 (docs: Apple and Microsoft set aside, 0114; roster's "Invite an artist" dropped) and #287 (Discord's button in its Blurple with its own mark, VM Website's KS12; 0112 amended). The side lane's #279, #281 and #282.
- **`main`** is 7cccc86b (#287), then the docs PR that carries this file. The kernel is `0.1.0-dev.9`. Progress: 55 of 62 steps to v1.0 (88%).
- **Open:** the side lane's #283 (head fac63011) and #284 (46992031), green, waiting for VM Website's measure (asked 2026-12-21); each merges `main` before it lands.

## State

- **K2 step 9, outside sign-in:** Google (#235, #272, #275), Discord (#280, #287) and GitHub (#285) are built. Apple and Microsoft are set aside until the owner asks (decision 0114). Left: the three signing in on staging with the owner's keys.
  - Discord has no ID token: who signed in is read from `/users/@me`, its address verified only when `verified` is true. Its button is Discord's Blurple with Discord's own white Symbol (two required theme tokens, `color.provider.discord-fill` and `-words`).
  - GitHub is an OAuth app, its keys sent in the token request's body: `/user`'s `id` is the subject, and only the verified primary address of `/user/emails` counts, read 100 at a time, ten pages at most. Its button is words alone.
  - Each redirect address is `https://vybesite.com/api/auth/oauth/<google|discord|github>/callback` on staging; Settings › Sign-in shows it.
- **Roster's "Invite an artist"** is dropped (the owner, 2026-12-20): staff invite from People › Invites, then link the account on Members.
- **The side lane, M34** (its Result is on #284's branch, in `dev plans/2026-12-19-side-lane-m34-owner-picks.md`): campaigns 0.1.4, `request_news`'s race (#279); community 0.4.2, nothing missed between a first read and the socket, and Roles' words name the pins (#281); shop 0.1.8, prices in US format (#282). Open: #283, the kit's notes over a modal dialog, and #284, community 0.4.3 (Fire's place two figures wide, the heading at 390 px). VM Website closed CM39 and KS10 itself (its boards' slips).
- **VM Website** has deployed MechFrame's `main` at 78ed0d7a (its df151ba, deployment be97bc3e, 2026-12-20 9:32 PM Eastern): kernel `dev.7`, Discord on its pages, sign-in off (no keys), no mail, Stripe or products. It measured #287 clean (Dev 55), and takes `main` with #285 and #287 on the owner's word, after drawing GitHub's card on its AdminSignIn board. SI26 (its board's button words at line height normal) is its own: its boards move to 1.3.
- **Step 2b** waits for the owner's CORS and VM Website's measures. **The v1.0 gate's** answers stand; the freeze is the owner's word.

## Next

**Main lane** (`dev plans/2026-12-21-next-session-m5h-staging-sign-in.md`):

1. **VM Website takes `main`** (the owner's word), so staging has kernel `dev.9`.
2. **Google, Discord and GitHub on staging, with the owner:** the steps for each app and its redirect address; the owner types the keys on Settings › Sign-in. Then a real sign-in and a link from `/account` for each, which VM Website checks. A fault found there is a test first, here.
3. **The launch's other staging checks, with the owner:** the bucket's CORS and a staging upload (step 2b); Stripe's test keys, webhook and a test order (step 5).

**Side lane** (`dev plans/2026-12-21-side-lane-m35-land-and-pick.md`): land #283 and #284 once VM Website has measured them, then the owner's pick.

## Open questions for the owner

- **The freeze** (decision 0091), on your word. **Stripe:** test keys and the webhook on staging, before the launch. **The bucket's CORS at Cloudflare** (decision 0080), then a ~400 MB staging upload.
- **KS11** (Admin › AI's note edge, VM Website's find): redraw its board to the built page, or a kernel change.
- **Guest erasure (#219), to confirm:** a guest's checkout pending at erasure keeps the buyer's details once paid.
- **Wording:** two Vibrant Mindz phrases are drawn in every theme (#218).
- **Review bots:** Codex reached its usage limit on #287 (your account's plan); CodeRabbit runs out hourly.
- **End to end's setup** got a 403 from packages.microsoft.com once (#285; the re-run passed). If it comes back, whether `e2e.yml` skips that source is yours.
- **A cloud session for one MechFrame job** (the side lane asked, 2026-12-16): the rules in `C:\DEV` would need writing into the repo first.
- **Clean-up:** three old worktrees (`discography-0-1-0`, `remote-control-standby-7caa13`, `roster-contract-owner-a7eeaa`; `cmd /c rmdir` each `node_modules` junction first) and the ledger's old assets.
- **`CLAUDE.md`** is 170 lines, over the workspace's 150: lean it, or not now.

## Notes

- **IDs:**
  - **Main lane:** decisions 0091 (the freeze's) and 0115 to 0117; migrations `kernel_0023`, `shop_0002`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`. M5g used 0112 to 0114, and no migration.
  - **Side lane:** decisions 0109 and 0110; migrations `community_0005`, `discography_0004`, `embeds_0001`, `kernel_0020`, `kernel_0024`. M34 used none.
  - **Kernel builds:** `dev.7` (#280), `dev.8` (#285), `dev.9` (#287); the next is `dev.10`.
- **Traps met in M5g:**
  - Vitest inlines an asset under 4 KB as a `data:` URI: a test matches the file's name inside it, not its path.
  - GitHub's `/user/emails` is paged (30 by default): ask for 100 and stop at a short page.
  - A fake provider that takes every way of sending the keys hides the wrong one: the GitHub fake refuses the Authorization header.
  - A docs PR that lands first gives the next PR a conflict in SPEC's change log: merge `main`, keep both rows, the newer first.
  - Find the docs tests narrowly: a loose grep ran 1,643 tests (34 minutes). No test reads the root `CLAUDE.md` or `AGENTS.md` since #164; `cli/tests/test_review_91.py`'s `INSTALL_DOCS` reads `cli/README.md` and `docs/COMMANDS.md`.
  - M34's, in its Result: TanStack Query's `context.signal` marks the whole query; `invalidateQueries` during a first read folds into it; content moved into a dialog's top layer needs stable nodes.
- **Still true:** no full local suite before a push; CI's full suite gates landing (about 20 to 35 minutes), and Auto-fix doesn't wake on success: ask the owner to say "land".

## Warnings

- Nothing from VybeSite's `dev plans\` or `snapshots\`.
- Never edit `C:\DEV\VM Website`, never type a key for the owner, never create a third-party account, and never apply a site's `railway.ts`. CI's security gates are the owner's to edit.
- No suite calls Stripe or a real OAuth provider: the harness's fakes.
