# Changelog: backups

## 0.1.2

- Added: its two emails carry names for staff, shown by a site's Email log: Backups stopped working, and Backups work again (decision 0128). No email's own words change. It requires the kernel `^0.1.0-dev.14`: run `mechframe upgrade kernel` first. No migration.

## 0.1.1

The admin's page, `/admin/backups` (`dev plans/contracts/backups.md` §2).

- How the copies are doing in one of four states: Working, Failing with since when and why, Not tested yet, and Not set up with the steps and the variables still missing.
- The copies, newest first: how each went, its size, whether its files are in the store, and what it's kept as.
- Back up now and Test the newest copy, for `backups.backup.manage`. The page keeps itself fresh while one is under way.

## 0.1.0

The backend and the command (decision 0127, `dev plans/contracts/backups.md`).

- A nightly copy of the database, by Postgres's own tools, encrypted before it leaves the site, with a signed manifest of what's in it.
- Every file in both of the site's buckets, copied once and again when it changes, kept 30 days after it's gone.
- 7 daily, 4 weekly and 3 monthly copies stay, and every copy for its first two days.
- A weekly test that restores the newest copy into a database of its own and compares it.
- One email when copying starts failing and one when it works again.
- `python -m backups`: `key`, `list`, `restore` into an empty database, and `files --to-storage`.
