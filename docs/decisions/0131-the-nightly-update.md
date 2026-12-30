# 0131: a site updates itself at night, and may go back a version on a database that's ahead

- **Date:** 2026-12-30
- **Status:** Decided; applied with its PR, part 4 of `dev plans/contracts/site-updates.md`. The owner chose the approach on 2026-12-30 ("Automatic, test site first"). Each site is off until its own owner turns it on. Amended 2026-12-30, after the first run on the test site: point 9; and the same day, on GitHub's schedule: point 10.
- **Context:**
  - Parts 1 to 3 gave one command that takes everything, and a reason to hold what an owner should see. Nobody runs that command at night.
  - The owner of a site is often away for hours. An update that breaks a page has to be undone with nobody there.
  - A host puts back code, never a database. Alembic refuses a database that holds a revision it has no file for, so the version before an update with a migration in it can't deploy again: its pre-deploy step fails.
- **Decision:**
  1. **The job is the site's own,** `.github/workflows/update.yml`, made with the site. The steps are MechFrame's, `tools/site_update.py`, run from the clone the update comes from, so a fault in one is mended once.
  2. **It takes, checks, then goes live.** The update is committed to the branch `mechframe/update`; every check in the site's `ci.yml` runs on that commit, end to end included; then the database is copied, the site deployed, and its pages read for five minutes. Only then does the commit go to `main`, so `main` is always what's live.
  3. **Well means the pages that answered before still do:** the health check, the home page, the scripts and stylesheets it loads, and up to 20 pages of the site's own sitemap. A page that fails two looks in a row is down. One that was wrong before isn't blamed on the update.
  4. **Going back is a deploy of the version before,** by the same command as going forward. `backend/migrations/ahead.json` goes with it and names every migration of the update. While the database holds only revisions named there, and that version has none of its own to add, `kernel.migrate` runs nothing and says so. Without the file, a database that's ahead is refused, in words now and not a traceback. The next update that has those migrations takes the file away.
  5. **What waits, or went wrong, is one GitHub issue** in the site's repository, in plain words. It's written over each night, and comments when something new is said, since a comment is mailed and an edit isn't. A hidden line in it is the job's memory.
  6. **A yes is a run of the workflow that names MechFrame's commit.** A later commit isn't covered. A conflict and a destructive migration can't be said yes to: someone takes those by hand. So is one that changes `.github/workflows/` at the repository's top, which GitHub won't let a workflow's token push.
  7. **After an update is put back, the next one waits for a yes,** however many nights pass. One that couldn't be put back stops every update until its issue is closed.
  8. **The host's token is in one job,** and nothing of the site's or npm's runs there. Railway's CLI is one file held to its hash.
  9. **The newest five of the job's own copies stay,** and older ones go once a deploy is live and well. The host never lets a copy it was asked for go by itself, so one would be left and paid for after every update. A copy is known by the whole of the name the job gave it, so a person's and the host's nightly ones are never touched. One that can't go is said in the run and stops nothing.
  10. **The schedule in the workflow says the earliest it starts, not when.** GitHub's documents say a schedule may be delayed or dropped, and ours have started 8 to 18 hours late (decision 0132, point 8). The job is the same whenever it starts and takes nothing twice, so something that keeps time can start it as a person does, by running the workflow, and GitHub's own start then finds nothing new.
- **Alternatives:**
  - *A pull request for what waits:* merging one wouldn't put the site live, so its button would lie; and a workflow's token can't open one unless the repository's settings are changed.
  - *The host's own rollback:* faster, since it builds nothing. But what it does with the pre-deploy step isn't documented, nor whether a project's token may ask for one, and it would be a second way to deploy to keep right.
  - *Running the migrations' downgrades:* what people did on the site since would go with them.
  - *Letting any unknown revision pass:* a migration's file that went missing would look like a site that went back on purpose.
  - *Pushing to `main` first and reverting when it's unwell:* `main` would say something is live before anyone knows it's well.
  - *A service of ours that updates every site:* it would hold every site's keys, and this public repository would have to list them.
- **Consequences:**
  - A run that takes something costs its site about the minutes of one full CI run and ten more. One with nothing new costs one or two.
  - A site connected to its repository on Railway would deploy twice, once by the job and once by its push, so a site with updates on isn't connected.
  - The first update of a site from before this can't go back over a new migration, since the version before doesn't read the file. That one is held for its owner in any case (decision 0130).
  - It reads pages and doesn't run them: a fault only a browser would meet is for the end-to-end tests, before.
  - The spec is 1.5, a minor: it adds, and breaks nothing.
- **See:** SPEC 10 and 12; decisions 0049, 0129 and 0130; `tools/site_update.py`, `tools/site_pages.py`, `tools/site_issue.py`; `kernel/backend/kernel/migrate.py`; `cli/tests/test_site_update.py`, `kernel/tests/test_migrate.py`.
