---
feature: Sites take MechFrame's updates by themselves, a test site first
status: approved as an approach, built in five parts, each merged on the owner's yes
approved: 2026-12-30 (the owner, on a card: "Automatic, test site first")
plan: docs/plans/module-roadmap.md, the framework tool `fleet` (brought forward); SPEC 10, 12 and 13
pr: read from GitHub just before each push
---

# Contract: automatic site updates

## 1. Goal

When MechFrame changes, every site made with it gets the change without anyone copying it across: overnight, on its own, and only if the site's own checks pass. A test site takes each change first. Anything that changes a design, a setting or money waits for the site's owner.

Today a site takes the kernel with one command, and each module by `remove` and `add`, which means taking out everything that requires it first. An agent does it by hand, once per site per update. That was fine with one site.

## 2. How it runs

1. A pull request lands on `main`.
2. That night **the test site** follows `main`: it updates, runs its checks and goes live.
3. If it's still well the next night, that commit becomes **released** (the branch `released`).
4. Each other site follows `released`, by a job **in its own repository**. MechFrame never lists its sites or reaches into one, so no site's name is in this public repo.
5. A site that has **held** an update says why in plain words, in one issue in its own repository, and stays as it was until its owner says yes.

Every site is off until its owner switches it on.

## 3. The parts

**Part 1: `mechframe upgrade <id>...` and `upgrade all`** (decision 0129).

- `all` is the kernel, the template and every module the site has, from one commit, in one run.
- The same table, `--from`, `--merged` and `--dry-run` as `upgrade kernel`; whole or not at all.
- What the site would end up with is checked before anything is written: `requires`, `conflicts`, and settings no one else sets.
- A module's new settings are written where `add` writes them, and printed.
- It never goes back to an older copy.
- **Two changes to one of the template's files, in places apart, are joined** (decision 0133, after a dry run on a real site). A site edits those: its README, `web/package.json` for its fonts. Without this, every change to a dependency would wait for a person. A copied file of the kernel's or a module's that the site edited still stops the run. The nightly job keeps the site's own document (a `.md` file) where the two can't be joined.

**Part 2: what an update touches** (decision 0130). `updates.json`, beside `advisories.json`:

- Each entry is `{id, module, version, theme, touches, says}`; `touches` is any of `design`, `settings` and `money`, or none; `says` is one plain sentence for a site's owner. `version` is the module's that brings it, and `theme` is for a change to one theme.
- CI fails a pull request that changes a stylesheet, a theme, the template's settings or a module that takes money (`payments`, and any that requires it) without an entry, so each says whether it touches anything.
- `mechframe upgrade --json` answers what the run brings: versions, new settings, new migrations and which are destructive, conflicts, and the entries that are new to the site.
- **Held:** a conflict; a new required setting; a destructive migration; a refusal; a new entry, for the kernel or a module the site has, that touches anything; or, once for each site, a copy from before there were entries.

**Part 3: a migration leaves the version before it working** (decision 0130, with part 2). SPEC 10 gains the rule: a migration not marked `destructive` only adds, so the site's last version runs on the new tables. A test reads every migration for what would take something away. Going back is then the old code alone, and the data stays.

**Part 4: the site's job,** `.github/workflows/update.yml` in the template (decision 0131). Its steps are `tools/site_update.py`, here, so a fault in one is mended once.

- Nightly, after the `backups` module's copy, and by hand. It does nothing unless the repository's variable `MECHFRAME_UPDATES` is `on`. `MECHFRAME_FOLLOWS` is `released`, or `main` for the test site and no other. There, a change to the design or money goes live with nobody asked (the owner, 2026-12-30, on a card: "Yes, test site only"), so they're asked once, on the real site. A setting still waits, and so does the update after one that was put back. GitHub starts a schedule hours late, so on the test site a scheduled run takes nothing until the last update has had its day.
- In order: `upgrade all`; every check in the site's CI, end to end included; a copy of the database, named after the commit; the deploy, whose migrations and health check already stop a bad one before it takes traffic; then the site's own pages read for five minutes (ten, as approved, cost each site more of its GitHub minutes than it told).
- Well: the commit goes to the site's `main`, and of the copies made here the newest five stay. The host never lets one go by itself. No other copy is touched: not a person's, nor the host's own nightly ones. Unwell: the version before is deployed again, and the issue says what failed. The next update then waits for a yes.
- Going back leaves the database ahead of the code, which Alembic refuses. `backend/migrations/ahead.json` says it's on purpose, and the next update takes it away.
- Held: one issue, brought up to date each night, not a pull request: merging one wouldn't put the site live. Its owner's yes is a run of the workflow that names the commit they saw, so a later change isn't covered by it.
- By hand, it also puts what's on the site's `main` live with no update in it.
- One token, for that site's environment alone, typed by its owner into its repository's secrets.

**Part 5: `released`** (decision 0132). A nightly job here moves the branch, forward only, to the commit the test site has run since the night before. The test site's health check says which one, and for how long. By hand for an urgent fix.

## 4. Not in it

- A page listing every site and its version (the rest of `fleet`).
- Taking part of an update: updates come in order, so what follows a held one waits with it. An urgent fix can be taken alone with `upgrade <id>`.
- Merging a file both sides changed: that stays an agent's.
- Any host but Railway.

## 5. Proven by

- **Part 1:** `cli/tests/test_upgrade_modules.py`; and a real site's last nine updates run again from its history, each giving the files the update by hand gave.
- **Parts 2 and 3:** each reason to hold has a test, and CI's own check is seen failing first.
- **Part 4, on the test site before any other:** an update that goes live; a held one; a deploy that fails its health check; one that goes live unwell and is put back, with a migration in it; and a copy of the database restored.
- **Part 5:** a commit the test site never ran, or ran unwell, isn't released.

## 6. To settle while building

- Nothing. Whether a project's token may copy the database with Railway's CLI (`railway postgres pitr backup create`), which its documents don't say, was tried on the test site: it may (2026-12-30).
