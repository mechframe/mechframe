# Main lane (M5g): Google on staging, then K2 step 9's other providers

> **Overtaken, 2026-12-20 (the owner's answers):** job 2 is done: Discord (#280) and GitHub (#285) are in, and Apple and Microsoft are set aside until the owner asks (decision 0114). Job 3 is answered: roster's "Invite an artist" is dropped. Left of this prompt is job 1, with Discord and GitHub beside Google. Don't ask the owner for another provider. M5g's close writes the next prompt.

Written 2026-12-19 at M5f's close, from the verified state. Main checkout `C:\DEV\AI-DevKit`, on `main`. The side lane runs beside you (`CLAUDE.md`, "Two lanes"); its prompt is `dev plans/2026-12-19-side-lane-m34-owner-picks.md`.

## 1. The project

MechFrame: website modules an agent copies into a site (`CLAUDE.md`). Nothing of MechFrame's is deployed. VM Website (`C:\DEV\VM Website`, its own sessions) builds the first site from `main` and deploys it to https://vybesite.com. Read its notes; never edit there.

## 2. Rules beyond the CLAUDE.md files

- **Never type a key for the owner** and never make a provider's app: Google Cloud, Apple Developer and the rest are the owner's accounts. Give the steps; the owner types.
- **Auth work starts from the contract tests** (SPEC 14.13) and takes the `auth-threat-model-checklist` skill. No suite calls a real provider: `harness/oauth_fake.py`.
- **A change to the kernel's contract steps the dev build** (decision 0102): `0.1.0-dev.7` is next, with a row in `tests/test_kernel_requires.py`'s `ADDED` when modules may call what it adds.
- **A PR drawn to VM Website's boards lands only after VM Website measures it.**
- **The side lane** owns what its prompt names; ask it before touching `modules/community/`, `modules/shop/` or `modules/campaigns/`.

## 3. The state (verified 2026-12-19)

- **`main`:** 029a37dc (#277), then the docs PR that carries this file. Kernel `0.1.0-dev.6`. v1.0 is at 88% (55 of 62). No other PR open, nothing half-done.
- **K2 step 9:** Google is in, backend (#235) and web (#272, decision 0111), with Settings › Sign-in for its keys (#275). `docs/HANDOFF.md` has the rest of M5f.
- **VM Website** has deployed `main` at 071f9345 (its b9112eb): kernel `dev.6`, Google off, no mail. It hasn't taken #274 or #275. Read its `docs/HANDOFF.md` first.

## 4. The job, in order

1. **Google on staging, with the owner.** Give them the steps, one at a time:
   - in Google Cloud: a project, the consent screen (name, support address, the site's domain), an OAuth client of the Web kind;
   - its redirect address: the one Settings › Sign-in shows on staging, `https://vybesite.com/api/auth/oauth/google/callback` if the page agrees;
   - the keys: `OAUTH_GOOGLE_CLIENT_ID` and `OAUTH_GOOGLE_CLIENT_SECRET` in the host's variables, typed by the owner, or on Settings › Sign-in once VM Website takes #275 (ask it to).
   - Then a real sign-in and a link from `/account`, and ask VM Website to check both. A fault found there is a test first, here.
2. **The next provider:** ask the owner which of Apple, Microsoft, GitHub and Discord comes first, each with its pros and cons (`dev plans/contracts/k2-oauth.md`; GitHub's verified primary address; Apple's name sent once and its cross-site POST). One PR each, its contract rows' tests first.
3. **Roster's "Invite an artist"**, only once the owner answers (section 5).

## 5. Ask the owner, don't decide

- **Roster's "Invite an artist":** the Members board no longer draws it, and roster can't know an invite's role. Drop it, or a roster setting naming the role?
- **The providers' order** (job 2).
- **Leaning `CLAUDE.md`:** 170 lines, over the workspace's 150 (`C:\DEV\LEAN-CONTEXT-PROMPT.md`).
- `docs/HANDOFF.md`'s other open questions. The freeze (decision 0091) is on the owner's word.

## 6. Environment and traps

- `docs/HANDOFF.md`'s Notes has the traps. Python by path: `.venv/Scripts/python.exe -m …`; `MECHFRAME_REQUIRE_DB=1` for every local pytest; end a background run in the tests' own exit code.
- Vitest: `node node_modules/vitest/vitest.mjs run --pool=threads <paths>`.
- Browser tests from a throwaway config under `test-results/e2e-config/`, two workers; tell the side lane before and after.
- Nobody wakes you when CI passes (20 to 35 minutes): ask the owner to say "land".

## 7. IDs

- **Main lane:** decisions 0091 (the freeze's), 0112 to 0114; migrations `kernel_0023`, `shop_0002`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`.
- **Side lane:** decisions 0109, 0110; its migrations are in its prompt.
- Next PR number: GitHub's highest plus one, read just before the push.

## 8. Promotion candidates (the owner approves)

- pytest with an empty path list runs the whole suite: check a computed list first (`windows-shell-and-tool-traps` or `verify-real-pass`).
- A settings card's save sets its query from the save's own answer rather than reading again, so a failed read can't pass for a failed save (a React lesson).
- M33's, in its Result: the esquery trap and "run each new test alone" (`verify-real-pass`); "make the suspected cause happen on purpose before naming it" (`DEBUG_PROTOCOL.md`).
