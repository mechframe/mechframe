# Handoff

Overwritten every session. This one: 2026-12-17, Claude Code on the owner's machine, the main lane: both lanes closed (M5e and M32), and both next prompts written.

- **Landed since M5e's close:** the side lane's #257, #259, #260, #261 and #262, with docs in #258 and #263. No other PR is open and nothing is half-done.
- **`main`** was dbe37026 (#263), then this docs PR. The kernel is `0.1.0-dev.3`. Progress: 55 of 62 steps to v1.0 (88%).

## State

- **Community is 0.4.0:** unread counts per channel and a "New" line (#259, decision 0106, `community_0003`), and pinned messages (#261, decision 0108, `community_0004`). Its browser tests hold on a busy PC (#257).
- **Words fit any site, and dates are in US order everywhere** (#260, decision 0107; SPEC 8). ESLint and `tests/test_us_dates.py` hold it. It stepped blog, media, pages, campaigns and social.
- **portfolio 0.1.3** (#262): VM Website's PF1 to PF3.
- **CI's database** starts with `python -m tools.ci_postgres`: Docker Hub, or else Docker's copy on Amazon (#261).
- **Invites are in** (#253, decision 0099; `dev plans/contracts/k2-invites-and-keys.md`, part A). **API keys (part B) wait** for the first thing that needs one; 3 contract cases stay expected failures until then.
- **VM Website** has `main` at 020b457b, all but social, and reports it deployed on its staging. No invite goes out there until the site has mail. It waits for the sign-in pages.
- **Step 2b** waits for the owner's CORS and VM Website's measures. **The v1.0 gate's** answers stand; the freeze is the owner's word.

## Next

**Main lane** (`dev plans/2026-12-17-next-session-m5f-signin-pages.md`):

1. **The sign-in pages to VM Website's boards** (SI1 to SI11, SI21), with PF4, the admin menu's order. Beside it, one contract for the owner: a site's own mark, art, words and footer there, a Name and a news box on Create an account, and KS1 and KS2.
2. **K2 step 9's web** (Continue with Google, Connected accounts): the boards are ready. It's K2's last step.
3. Roster's "Invite an artist" can now open `/admin/people/invites?role=…`.

**Side lane** (`dev plans/2026-12-17-side-lane-m33-small-faults.md`, the owner's pick, 2026-12-17): the small faults M32 saw and left alone.

## Open questions for the owner

- **KS1, Google on `/sign-up` too:** VM Website relays it as your pick. The contract you approved names the sign-in page only, so it needs your word here.
- **The freeze** (decision 0091), on your word. **Google on staging:** your app's keys once step 9's web is in.
- **Guest erasure (#219), to confirm:** a guest's checkout pending at erasure keeps the buyer's details once paid.
- **Stripe:** test keys and the webhook on staging, before the launch. **The bucket's CORS at Cloudflare** (decision 0080), then a ~400 MB staging upload.
- **A cloud session for one MechFrame job,** for its tests' sake (the side lane asked, 2026-12-16). It sees only what's in the repo, so the rules in `C:\DEV` would need writing there first.
- **Wording:** Roles' words for `community.channel.manage` don't mention pins; shop's prices follow the reader's browser; two Vibrant Mindz phrases are drawn in every theme (#218).
- **Clean-up:** old worktrees (`cmd /c rmdir` each `node_modules` junction first) and the ledger's old assets.
- **`CLAUDE.md`** is over the workspace's 150 lines: lean it, or not now.

## Notes

- **IDs:**
  - **Main lane:** decisions 0091 (the freeze's), 0103, 0104 and 0111 to 0114; migrations `kernel_0023`, `shop_0002`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`.
  - **Side lane:** used 0106 to 0108. It has 0109 and 0110; migrations `community_0005`, `discography_0004`, `embeds_0001`, `kernel_0020`, `kernel_0024`.
- **Traps met:**
  - A path that doesn't exist stops pytest before any test, and a background command that ends in `echo` still reports success: end it in the tests' own exit code.
  - `audit.record` must be called directly: `tests` read the action off the call, so a helper that takes it fails them.
  - `refreshSession` drops personal queries: a landing that finishes after it keeps its data in state.
  - A `tr` drawn as a grid loses its table roles in some browsers: give the roles by hand.
  - On a busy PC Vitest's fork workers don't start (`--pool=threads`), and specs time out: check the CPU, then run them again before blaming the change.
  - CI's font is wider than Geist: a board test measures a head against its words, not a fixed height.
  - A red "Initialize containers" is the image store, not the code: read the job's log first.
  - A bot's quota can run out mid-PR: CodeRabbit's check says "skipping", not failed. Say so; don't count it as a review.
- **Still true:** no full local suite before a push; CI's full suite gates landing (about 35 minutes), and Auto-fix doesn't wake on success.

## Warnings

- Nothing from VybeSite's `dev plans\` or `snapshots\`.
- Never edit `C:\DEV\VM Website`, never type a key for the owner, never create a third-party account, and never apply a site's `railway.ts`. CI's security gates are the owner's to edit.
- No suite calls Stripe or a real OAuth provider: the harness's fakes.
