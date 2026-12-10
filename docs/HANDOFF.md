# Handoff

Overwritten every session. This one: 2026-12-10, Claude Code on the owner's machine, session M5c, the main lane. It wrote K2 step 11's contract for the owner's approval.
- **Landed since M5b began:**
  - #235, K2 step 9's backend (outside sign-in, decision 0095), at 8f042b23.
  - #237, M5b's close-out docs.
  - #238: CI's Python job went to 45 minutes, since a slow runner passed 30 three times. Payments' stale-signature contract case moved off a second boundary; it now tests +301, +330 and -330.
  - The side lane's #236 (community 0.2.1), at 3aaca9e1.
- **The owner's answers (2026-12-08):**
  - Step 11's contract comes next, before step 10's invites and Google on staging.
  - A link refused because another account has the identity lands on `next` with `oauth=taken`, not the contract's JSON 409.
  - An address the provider hasn't verified makes no account (the threat review's change, kept).
- **`main`** is 3aaca9e1 (#236), on top of #238, #237 and 8f042b23 (#235). The only open PR is this contract's. Progress is 85 % to v1.0 (53 of 62 steps).

## State

- **K2 step 9, outside sign-in: the backend is in (#235, decision 0095).** Google first, through Authlib (PKCE S256, the nonce), the ID token checked by joserfc (RS256, issuer, audience, expiry, nonce, by `kernel.clock`). The state is a keyed, single-use `auth_token` row (`oauth_state`, `kernel_0018`) bound to the browser's `__Host-mf_oauth` cookie. The owner's keys page is `/api/kernel/admin/oauth` (`kernel.oauth.manage`, no role holds it); a saved pair wins over `OAUTH_GOOGLE_CLIENT_ID` and `_SECRET`. The harness's `test` provider (`harness/oauth_fake.py`) stands in for Google in every suite.
  - The contract suite's 11 OAuth cases pass. 8 cases still wait: 5 on step 11, the API keys' 2 on step 10, and one that needs both.
  - `kernel/tests/test_oauth.py` has 49 tests. Nine mutants were planted in the security checks, and each was caught.
  - The threat review closed a pre-claiming takeover (an unverified provider address signing up). Codex and CodeRabbit found 6 more, each fixed test-first: an address changed between lookup and lock; the keys out of reach giving a 500; the missing `auth.user.verified` on a provider sign-up; the keys page naming the wrong pair; two test-isolation gaps.
  - **Left for step 9:** the web (sign-in buttons, the `oauth=` landings, Connected accounts, Settings → Sign-in), drawn to VM Website's boards, which aren't drawn yet (VM Website, 2026-12-08); Google signing in on staging with the owner's keys; then Apple, Microsoft, GitHub and Discord, one PR each.
- **K2 step 11: the contract is written, and nothing is built.** It's `dev plans/contracts/k2-lifecycle.md`.
  - A person asks with step-up, is signed out everywhere, and has 14 days in which a sign-in keeps the account.
  - Then the hourly `kernel.delete_accounts` runs every module's delete hook and the kernel's own erasure, deletes the account and emits `auth.user.deleted`.
  - The export, the abuse limits and every security mail but deletion's three (and the API key's, step 10's) were already built: the contract lists each.
  - The threat review added five tests: races with the job, a queued export, the freed address, the log line, and the Activity pages' words.
  - Codex added a sixth on #239: an address not yet confirmed can't ask, as with the export, and nothing is erased by an address unconfirmed at the due time. Otherwise a stranger who signed up with a guest's address could erase the guest's data.
  - CodeRabbit's five on #239 are folded in too:
    - two owners asking at once take turns on the `owner` role row;
    - an account with an unconfirmed address is erased by its id through `privacy.by_account`;
    - export copies are failed and left for the prune, so a late ZIP is still found;
    - a scrub, if chosen, writes `''` to the NOT NULL `user_agent`;
    - the audit promise in §1 is worded to fit §8, 3.
  - Migration `kernel_0021` is a partial index. Five questions wait for the owner (§8).
- **The side lane: community 0.2.1 is in** (#236, fast-forwarded to 3aaca9e1 after #237 and #238, with `main` merged in and the progress files made again). Its full report is `dev plans/2026-12-07-side-lane-community-021.md`'s Result.
  - **CodeRabbit's five findings** were each seen failing first, then fixed:
    - a block or an unblock tells both sides' sockets to read the card again;
    - a thread root's mention opens the clicked copy's card alone;
    - the inbox is one infinite query, re-read page by page on the socket's word, so a block reaches a row past the first page;
    - More conversations lets the socket's read finish first;
    - each socket reads the direct messages again on the server's first `online` frame, so a block between the page's read and the socket joining reaches it.
  - **VM Website** re-measured 4f43291 and 438ee4a, the same to the pixel, and gave its word on the last fix before the landing.
  - **At the landing:** `tests/`, `kernel/tests/contract/` and the targeted tests gave 941 passed, 1 skipped and 8 xfailed. Vitest ran 1,620 and community's 18 e2e specs passed. Lint and types were clean, and CI and the bots were clear.
  - **Job 2, #221's two kernel contracts,** waits on the owner's word. The side lane used no IDs.
- **Step 2b** waits for the owner's CORS and VM Website's measures. **The v1.0 gate's** answers stand (2026-12-07); the freeze is the owner's word.

## Next

1. **Main lane:** the owner answers `dev plans/contracts/k2-lifecycle.md`'s five questions. Then step 11 is built test-first in one PR, from the contract suite's 5 waiting cases and the contract's §7.
2. **Side lane:** #221's two kernel contracts, on the owner's word (`dev plans/2026-12-08-side-lane-m28-community-then-221.md`, job 2).
3. **VM Website** draws K2's sign-in boards (the buttons, the three `oauth=` landings plus `taken`, Connected accounts); the main lane builds step 9's web to them.

## Open questions for the owner

- **K2 step 11's contract** (`dev plans/contracts/k2-lifecycle.md` §8) asks five questions. Each has a recommended answer:
  1. Does every session end at the request? Recommended: yes.
  2. Is the account's row deleted, or kept as a tombstone? Recommended: deleted.
  3. Does the audit keep the person's IP and browser until the normal prune? Recommended: yes.
  4. Do moderation cases keep the case and blank the person's words? Recommended: yes.
  5. Is the dialog drawn in the kit's style now? Recommended: yes.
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
