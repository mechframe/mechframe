# 0132: `released`, what a test site ran well for a day

- **Date:** 2026-12-30
- **Status:** Decided; applied with its PR, part 5 of `dev plans/contracts/site-updates.md`. The owner chose it on 2026-12-30 ("Automatic, test site first"). Amended 2026-12-30, after the trials on the test site: points 7 and 8.
- **Context:**
  - Sites that update themselves (decision 0131) shouldn't be the first to meet a change. A pull request's checks run on made-up data for a few minutes, not on a site that's been up for a day.
  - MechFrame runs a test site of its own with every module in it and nothing real. It's behind a password, in a private repository.
- **Decision:**
  1. **Sites take from the branch `released`,** and the test site from `main`.
  2. **`.github/workflows/release.yml` moves it each night** at 08:45 UTC, before the test site takes that night's changes at 09:15, to the commit the test site runs, once it's been up for 20 hours and says it's well. So a change reaches other sites a day after it lands.
  3. **The test site says so itself.** With `HEALTH_SHOWS_BUILD=true` its health check, which is open so its host can read it, adds `build`: the lock's MechFrame commit, and how long the process has been up. A crash or a new deploy starts the count again. No other site shows it.
  4. **It only moves forward, along `main`,** since a site's database can't go back.
  5. **By hand for a fix that can't wait:** the same workflow, with a commit of `main`.
  6. It's off until the repository's variable `TEST_SITE_URL` names the site, which no file here does.
  7. **A change to the design or money alone doesn't wait on the test site** (the owner, 2026-12-30: "Yes, test site only"). It waited there first and on the real site after, so its owner said yes twice, and other sites got nothing until the first. The job knows a test site by the branch it follows: `main` is for one, and no real site follows it. What a site can't run without (a new setting), a conflict, a destructive migration and the update after one that was put back still wait.
  8. **On the test site a scheduled run takes nothing until the last update has had 20 hours.** GitHub starts a schedule late: MechFrame's own weekly runs started 8 to 18 hours after their time in each of the five weeks to 2026-12-28 (`gh api "repos/mechframe/mechframe/actions/runs?event=schedule"`). A second take in one day would start the count in point 3 again, and with changes landing daily nothing would ever be released. A run someone starts takes what's new at once.
- **Alternatives:**
  - *A variable of its own to say a site is a test site:* one more switch, and one more change to a workflow file each site has to take by hand, to say what `main` says already.
  - *A tag by hand for each release:* someone has to remember, and it proves nothing.
  - *Reading the test site's private repository, or letting it push here:* a key to keep, where a public health check needs none.
  - *Watching from the test site's own job:* it knows five minutes, not a day.
  - *A second branch that remembers what was tried the night before:* two runs a night and a branch more, and it couldn't tell a crash.
- **Consequences:**
  - The test site down, or not saying its commit, fails the run, which GitHub mails about. Nothing is released until it's well.
  - The test site's own changes restart it, so they put a release off by a night.
  - GitHub refuses a workflow's token a branch that holds a workflow file found on no other branch. When `main` changed a workflow twice in a day, the first of the two may be refused; the next night's goes.
- **See:** SPEC 12; decision 0131; `tools/release.py`, `tests/test_release.py`.
