# Handoff

Overwritten every session. This one: 2026-12-12, Claude Code on the owner's machine, session M5e, the main lane. It wrote K2 step 10's contract, then built invites and landed them on VM Website's measure.
- **Landed this session:** #251 (the contract) at 9e66ab48, and #253 (invites, decision 0099) at f56da782 by fast-forward, 2026-12-12 17:02 Eastern (22:02 UTC). The side lane's #252 and #254 (`kernel.people`, decision 0105) at f9f97f3c and f70924be, between them.
- **`main`** is f56da782, then the two lanes' docs PRs. The kernel is `0.1.0-dev.3`. Progress: 55 of 62 steps to v1.0 (88%).

## State

- **Invites are in** (#253; `dev plans/contracts/k2-invites-and-keys.md`, part A; SPEC 14.7; `docs/contracts/auth-api.md`). Staff send one from People's Invites tab, with a role they could grant themselves. It's a single-use link, good for 7 days, in the site's mail, and works in every sign-up mode.
  - The invited person picks a password at `/auth/invite`. An address with an account by then gets a page of its own, with Sign in.
  - Accepting asks again whether the sender could still grant the role, and takes the role's row before the accounts'. Two people can't deadlock on it.
  - A send replaces the address's ended invite, and a refused send counts toward no limit.
  - The kit's `Table` takes `stacks`: each row is a block at 600 px and under. Modules may use it from kernel `0.1.0-dev.3`.
- **API keys (part B) wait** for the first thing that needs one (the owner, 2026-12-12). Their design is in the same contract; 3 contract cases stay expected failures until then. The rest of the auth contract suite passes (175).
- **VM Website measured #253 twice** at 1440 and 390, and has taken it: its lock names f56da782, and it reports it live on its staging, where no invite has gone out because the site has no mail yet. It brought migration `kernel_0022`. Its record: `C:\DEV\VM Website\dev plans\2026-12-12-premerge-invites-253.md`.
- **Review:** CodeRabbit found 13 in two passes: 12 fixed, one answered. It was rate-limited on the last push, and cubic skipped it as a merge, so no bot read 6489ab25 (a long role name on a phone, and the build check's reader).
- **The side lane** (worktree `discography-single-from-file-2fee24`) moved all eight modules that named kernel tables onto `kernel.people` (#252, #254). It reports the owner's picks for what's next, all three in this order: community's shaky end-to-end tests (under way on `test/community-e2e-steady`), a gap in community (unread counts in channels, or pins), then the wording items below. `dev plans/2026-12-12-side-lane-m32-owner-picks.md` has them as candidates until its close.
- **Step 2b** waits for the owner's CORS and VM Website's measures. **The v1.0 gate's** answers stand; the freeze is the owner's word.

## Next

`dev plans/2026-12-12-next-session-m5f-signin-pages.md` has the detail.

1. **The sign-in pages to VM Website's boards** (SI1 to SI11, SI21), a PR of its own, also the owner's picks (2026-12-12). With it, one contract for the owner: a site's own mark, art, words and footer there, a Name and a news box on Create an account, and KS1 and KS2.
2. **K2 step 9's web** (Continue with Google, Connected accounts): the boards are ready. It's K2's last step.
3. Roster's "Invite an artist" can now open `/admin/people/invites?role=…`.
4. Fold in the side lane's results, and republish the ledger after each step change.

## Open questions for the owner

- **KS1, Google on `/sign-up` too:** VM Website relays it as your pick. The contract you approved names the sign-in page only, so it needs your word here.
- **The freeze** (decision 0091), on your word. **Google on staging:** your app's keys once step 9's web is in.
- **Guest erasure (#219), to confirm:** a guest's checkout pending at erasure keeps the buyer's details once paid.
- **Stripe:** test keys and the webhook on staging, before the launch. **The bucket's CORS at Cloudflare** (decision 0080), then a ~400 MB staging upload.
- **Clean-up:** old worktrees (`cmd /c rmdir` each `node_modules` junction first) and the ledger's old assets.
- **Wording:** other modules' dates in TimeAgo's US order; a video's captions "Replace" as "Replace captions"; two Vibrant Mindz phrases drawn in every theme (#218).

## Notes

- **IDs:**
  - **Main lane:** used 0099. It has 0091 (the freeze's), 0103, 0104 and 0111 to 0114; migrations `kernel_0023`, `shop_0002`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`.
  - **Side lane:** used 0105. It has 0106 to 0110; migrations `community_0003`, `discography_0004`, `embeds_0001`, `kernel_0020`, `kernel_0024`.
- **Traps met:**
  - A path that doesn't exist stops pytest before any test, and a background command that ends in `echo` still reports success: end it in the tests' own exit code.
  - `audit.record` must be called directly: `tests` read the action off the call, so a helper that takes it fails them.
  - `refreshSession` drops personal queries: a landing that finishes after it keeps its data in state.
  - A `tr` drawn as a grid loses its table roles in some browsers: give the roles by hand.
  - A grid's `auto` column takes a long word's whole width: `minmax(0, 1fr) fit-content(50%)`.
  - Four admin Vitest files and 18 community specs can time out while other projects render on this PC: check the CPU, then run them again before blaming the change.
  - A bot's quota can run out mid-PR: CodeRabbit's check says "skipping", not failed. Say so; don't count it as a review.
- **Still true:** no full local suite before a push; CI's full suite gates landing (about 35 minutes), and Auto-fix doesn't wake on success.

## Warnings

- Nothing from VybeSite's `dev plans\` or `snapshots\`.
- Never edit `C:\DEV\VM Website`, never type a key for the owner, never create a third-party account, and never apply a site's `railway.ts`. CI's security gates are the owner's to edit.
- No suite calls Stripe or a real OAuth provider: the harness's fakes.
