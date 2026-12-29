# Changelog: backups

## 0.1.0

The backend and the command (decision 0127, `dev plans/contracts/backups.md`). The admin's page comes in 0.1.1.

- A nightly copy of the database, by Postgres's own tools, encrypted before it leaves the site, with a signed manifest of what's in it.
- Every file in both of the site's buckets, copied once and again when it changes, kept 30 days after it's gone.
- 7 daily, 4 weekly and 3 monthly copies stay, and every copy for its first two days.
- A weekly test that restores the newest copy into a database of its own and compares it.
- One email when copying starts failing and one when it works again.
- `python -m backups`: `key`, `list`, `restore` into an empty database, and `files --to-storage`.
