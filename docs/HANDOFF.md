# Handoff

Overwritten every session. This one: 2026-12-08, Claude Code on the owner's machine, session M5b, the main lane (one context compaction partway through).
- **Landed:** #235, K2 step 9's backend (outside sign-in, decision 0095), at 8f042b23; then this close-out's docs PR, #237; then #238, CI's Python job to 45 minutes (a slow runner passed 30 three times) and payments' stale-signature contract case off a second boundary (±301 became ±330).
- **The owner's answers (2026-12-08):** step 11's contract next, before step 10's invites and Google on staging; a link refused because another account has the identity lands on `next` with `oauth=taken` (not the contract's JSON 409); an address the provider hasn't verified makes no account (the threat review's change, kept).
- **`main`** is #238 on top of #237 and 8f042b23 (#235). Open: the side lane's #236 only. Progress is 85 % to v1.0 (53 of 62 steps).

## State

- **K2 step 9, outside sign-in: the backend is in (#235, decision 0095).** Google first, through Authlib (PKCE S256, the nonce), the ID token checked by joserfc (RS256, issuer, audience, expiry, nonce, by `kernel.clock`). The state is a keyed, single-use `auth_token` row (`oauth_state`, `kernel_0018`) bound to the browser's `__Host-mf_oauth` cookie. The owner's keys page is `/api/kernel/admin/oauth` (`kernel.oauth.manage`, no role holds it); a saved pair wins over `OAUTH_GOOGLE_CLIENT_ID` and `_SECRET`. The harness's `test` provider (`harness/oauth_fake.py`) stands in for Google in every suite.
  - The contract suite's 11 OAuth cases pass. 8 cases still wait: 5 on step 11, the API keys' 2 on step 10, and one that needs both.
  - `kernel/tests/test_oauth.py` has 49 tests. Nine mutants were planted in the security checks, and each was caught.
  - The threat review closed a pre-claiming takeover (an unverified provider address signing up). Codex and CodeRabbit found 6 more, each fixed test-first: an address changed between lookup and lock; the keys out of reach giving a 500; the missing `auth.user.verified` on a provider sign-up; the keys page naming the wrong pair; two test-isolation gaps.
  - **Left for step 9:** the web (sign-in buttons, the `oauth=` landings, Connected accounts, Settings → Sign-in), drawn to VM Website's boards, which aren't drawn yet (VM Website, 2026-12-08); Google signing in on staging with the owner's keys; then Apple, Microsoft, GitHub and Discord, one PR each.
- **The side lane:** community 0.2.0 landed (#233); 0.2.1 (DM2, VM Website's measure of 0.2.0, CM3) is #236 on `feat/community-021` (9ecc4540 at this close): CI was green and VM Website cleared it, then CodeRabbit left two minor findings, which the side lane is fixing; it lands after CI and VM Website's re-measure.
- **Step 2b** waits for the owner's CORS and VM Website's measures. **The v1.0 gate's** answers stand (2026-12-07); the freeze is the owner's word.

## Next

1. **Main lane:** `dev plans/2026-12-08-next-session-m5c-k2-step11-contract.md`: K2 step 11's contract for the owner's approval, then test-first.
2. **Side lane:** `dev plans/2026-12-08-side-lane-m28-community-then-221.md`: community 0.2.1's landing, then #221's two kernel contracts on the owner's word.
3. **VM Website** draws K2's sign-in boards (the buttons, the three `oauth=` landings plus `taken`, Connected accounts); the main lane builds step 9's web to them.

## Open questions for the owner

- **The freeze** (decision 0091 and SPEC's change log), on your word.
- **Step 10's invites and API keys:** when, after step 11 (roster's "Invite an artist" waits on invites).
- **Google on staging:** your Google app's keys, saved in Settings → Sign-in once the web is in; its redirect address is the page's.
- **The side lane's two kernel asks:** `auth.user.verified` carrying the address it confirmed, and a way to read a listener's oldest queued job. **A public `is_live`** for modules (#214).
- **Two kernel contracts from downloads 0.1.0 (#221):** hook 11's delete racing a new reference; admin routes and nav naming one permission.
- **Guest erasure (#219), to confirm:** a guest's checkout pending at erasure keeps the buyer's details once paid.
- **Stripe:** test keys on staging and the webhook, before the launch. **The bucket's CORS at Cloudflare** (decision 0080), then a ~400 MB staging upload.
- **Clean-up:** old worktrees (`cmd /c rmdir` each `node_modules` junction first) and the ledger's old assets.
- **Wording:** other modules' dates in TimeAgo's US order; a video's captions "Replace" as "Replace captions"; two Vibrant Mindz phrases drawn in every theme (#218).

## Notes

- **IDs:**
  - **Main lane:** used 0095 and `kernel_0018`. It has 0091 (the freeze's) and 0096; `kernel_0021`, `shop_0002`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`.
  - **Side lane:** 0079, 0092 and 0097; `community_0003`, `discography_0004`, `embeds_0001`, `kernel_0020`.
- **Traps met:**
  - The targeted set needs Vitest and the whole of each test file touched: CI caught the Activity pages' words for new audit actions, and `test_openapi.py`'s list of chosen redirects.
  - A new kernel setting goes in the site template's `railway.ts` and `.env.example`, then `tools.host_variables` (its guide reads `railway.ts`).
  - The contract suite's note in `progress.json` had drifted (128 and 27); count from a collect-only run and the `-rx` list.
- **Still true:** no full local suite before a push; CI's full suite gates landing, and Auto-fix doesn't wake on success.

## Warnings

- Nothing from VybeSite's `dev plans\` or `snapshots\`.
- Never edit `C:\DEV\VM Website`, never type a key for the owner, never create a third-party account (Google Cloud's OAuth app is the owner's), and never apply a site's `railway.ts`. CI's security gates are the owner's to edit.
- No suite calls Stripe or a real OAuth provider: the harness's fakes.
