# Changelog: backups

## 0.1.4

- Added: what becomes of its people in a test copy of the site (`privacy.py`'s `MADE_UP`, hook 21, decision 0168): the list of copies is the live site's, so none of it comes along. A test copy makes no backups and never touches the second store, whatever its variables say, and its page says so (`test_copy` on `GET /admin/status`).
- Added: `public.py` gives the database's way out and in to other modules (`facts`, `dump`, `load`, `scratch`, `ready`, `empty`), for `test-copy`. A dump can leave tables' rows out (`leave_out`).
- **To upgrade:** copy the module's files again over the site's. No migration, and no address moves; `GET /admin/status` also answers `test_copy`. It needs the kernel `0.1.0-dev.39` or later, so upgrade the kernel first.

## 0.1.3

- Fixed: when **Show more** fails, what's shown stays and a note beside it says what didn't come, with Try again. Every row went before, and the page said the whole list couldn't be loaded. A list read again in vain keeps its rows too, and says so.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: each seen failing first.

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
