---
feature: backups 0.1.0, a nightly encrypted copy of a site's database and files in a second store, tested every week by restoring it
status: approved
approved: 2026-12-29, the owner ("Approve all, Backups first")
plan: docs/plans/module-roadmap.md, the Care group (picked first by the owner, 2026-12-29)
pr: #335, the kernel's part (decision 0126); #338, backups 0.1.0 (decision 0127); #339, its admin page, 0.1.1
---

# Contract: `backups`

## 1. Goal

Every night the site's database and its uploaded files are copied, encrypted, to a second store with another company. Every week the newest copy is restored into a throwaway database and counted, so the admin can say "Last night's copy was tested and works" instead of "a backup ran". When the site is lost, one command brings it back.

**Why:** a host's own volume backups sit in the same account as the thing they back up, go when the volume is wiped, and leave out the buckets, where every song, picture and video is. Nothing in MechFrame copies anything today. Those host backups stay worth having: they're quicker to go back to, and this doesn't replace them.

## 2. Interfaces

**What's copied, and how long it's kept**

| What | How | Kept |
| --- | --- | --- |
| The whole database | `pg_dump`'s custom format, encrypted before it leaves the site | the last 7 daily, 4 weekly and 3 monthly copies |
| Every file in the private and the public bucket | once each, again only when it changes | while the site has it, then 30 more days |

Not copied: unfinished uploads, export ZIPs (gone in days by design), and the host's variables. The page says so, and names `ENCRYPTION_KEYS` as the one to keep somewhere safe: without it, what the site sealed (saved API keys, for one) can't be read from any copy.

**One copy, step by step** (`backups.nightly`, 08:15 UTC, one at a time):

1. Opens a read-only transaction, exports its snapshot, counts each table's rows and reads the migration heads.
2. Runs `pg_dump --format=custom --snapshot=<that one>`, so the counts and the dump are of the same instant. Its output is encrypted and sent as it's read, never written to the disk. The password goes by the environment, never on the command line.
3. Encrypts with AES-256-GCM in 1 MiB chunks. Each chunk is bound to its number and to whether it's the last, so a cut-short or reordered copy doesn't open. The key is made from `BACKUPS_KEY` and a salt of the copy's own.
4. Writes `manifest.json` last: when, the kernel's and modules' versions, the migration heads, each table's count, the size, the hash, all signed with the key. A copy with no manifest isn't a copy. Nothing in it is about a person.
5. Copies the files that are new or changed, in runs of at most 50 minutes, each queuing the next.
6. Drops what's past its keep. A store that refuses the delete because it's locked is fine: it's tried again the next night.

**The weekly test** (`backups.test`, Sundays, after the copy; or on request): fetches the newest copy, decrypts it, restores it into a new database `mf_check_<random>` on the site's own server, compares every table's count and the migration heads with the manifest, reads 20 files back from the store at random and checks their hashes, then drops the database. "Couldn't test", with the reason, when the database's user may not create one or the copy is over `test_max_mb`, since a test needs that much room again. It's never shown as passed.

**Admin page** `/admin/backups`:

- One line at the top, in one of four states: Working (last copy, last test, how many files), Failing (since when, and why in plain words), Not tested yet, Not set up (the steps).
- The copies: when, size, tested or not, kept as daily, weekly or monthly.
- **Back up now** and **Test the newest copy**.
- **No download and no restore button.** Both would hand the whole database to a stolen staff session.

| Route, under `/api/backups/admin` | Permission |
| --- | --- |
| `GET /status`, `GET /copies?cursor=` | `backups.backup.read` |
| `POST /copies` → 202, 409 `backups.busy`, 409 `backups.not_set_up` | `backups.backup.manage` |
| `POST /copies/{id}/test` → 202 | `backups.backup.manage` |

**Bringing a site back** is a command, run where the site's code and variables are. It needs the store and the key, not the old database:

```
python -m backups list
python -m backups restore <copy> --into <DATABASE_URL>
python -m backups files --to-storage
```

`restore` refuses a database that already has a table in it, with no flag to override. Then it settles what the copy brought back (below) and prints what's left by hand: the same `ENCRYPTION_KEYS`, orders paid since the copy (they're in Stripe, not in the database), and people who unsubscribed since.

**New in the kernel**

- **A hook, `recovery.py`'s `settle(db, copied_at)`** (the next free number). A restored database is a photo of the past, and some of it must not run again. The kernel's own part ends every session, voids every one-time link and code, erases again each account erased since the copy, and parks every queued or running job as failed with `HeldByRestore`, where System already offers Retry and Discard. Then each installed module's `settle` runs: `campaigns` puts a scheduled or half-sent newsletter back to a draft, and holds all sending until staff press Go on, since anyone who unsubscribed after the copy reads as subscribed again. Without this, a restore would send last week's newsletter twice.
- **`storage.list_files(after=, limit=, public=)`** and **`storage.read_range(key, start, length, public=)`**, so a 2 GiB file is copied in pieces of 16 MB and never held whole.

**Settings** (`backups`): `daily` 7, `weekly` 4, `monthly` 3, `files_days` 30, `test_max_mb` 2048.

**Variables,** environment only, typed by the owner: `BACKUPS_ENDPOINT_URL`, `BACKUPS_REGION`, `BACKUPS_BUCKET`, `BACKUPS_ACCESS_KEY_ID`, `BACKUPS_SECRET_ACCESS_KEY` (secret), `BACKUPS_KEY` (secret: 32 random bytes, made by `python -m backups key`). The start refuses a store that is one of the site's own buckets.

**Dashboard:** a Set up step while it's off. "Needs you" gets a danger when no copy has worked for 36 hours or the last test failed, and a warning when the copies sit at the same storage address as the site's files. Whoever holds `manage` gets one email when it starts failing and one when it works again.

**`backups.public`:** `latest(db)` answers when the last good copy and test were, for `site-remote` and `status-page` later.

## 3. Data

`backups_0001`, not destructive:

| Table | Columns |
| --- | --- |
| `backups_copy` | `id`, `started_at`, `finished_at`, `state` (running, done, failed), `reason`, `bytes`, `tested_at`, `test_state`, `test_reason` |
| `backups_file` | `bucket`, `key` (both the primary key), `etag`, `size`, `copied_at`, `missing_since` |
| `backups_erased` | `user_id`, `erased_at` |

These are for the page. When the database is what's lost, the manifests in the store say the same.

**Personal data.** An erased person is still in the copies until those age out, at most about 90 days with the defaults, and a site's privacy page should say so. `privacy.py`'s `delete_user_data` adds the account's id (never the address) to `backups_erased` and to `erased.json` in the store, which `settle` reads. Rows older than the oldest copy are dropped.

## 4. Files

- **PR 1, kernel:** `recovery.py`, `storage.py`, `jobs.py`, their tests and contract test; `campaigns`' `recovery.py`; SPEC 6 and 7 (a new minor version) and a decision record.
- **PR 2, the module's backend:** `modules/backups/backend/backups/` (`dump.py`, `seal.py`, `store.py`, `files.py`, `testing.py`, `restore.py`, `__main__.py`, `jobs.py`, `router.py`, `models.py`, `privacy.py`, `dashboard.py`, `public.py`), its migration, and the site template's `Dockerfile`.
- **PR 3, the module's web:** `web/pages/AdminBackups.tsx`.

**The `Dockerfile`** gains Postgres's own client tools, of the same major version as the site's database: `pg_dump` refuses a newer server, and a dump made by a newer one isn't sure to load into an older. An existing site adds the line by hand (`MODULE.md`). When the two don't match, the page says which number to change.

## 5. Conventions this follows

Decisions 0032 (storage) and 0115 (parts); 0035 (jobs) and 0037 (audit: each copy asked for, each test, each restore); 0052 (hooks); 0105 (a module names no kernel table: `pg_dump` takes them all without naming one). Secrets and addresses never reach a log, `pg_dump`'s own messages included: only its exit code and our words for it.

## 6. Non-goals

- Going back to any minute: the host's point-in-time recovery does that.
- Bringing back one deleted post or one old version: that's the trash (`revisions`, the Care group's third).
- A copy taken before each risky deploy (0.2.0), a site-chosen hour, and one page for every site's backups (`site-remote`).
- Copying the host's variables.

## 7. Acceptance

- **Failing first:** a site's database with rows in every module's tables is dumped, dropped, restored by the command and equal, table by table.
- A copy cut short, reordered, changed by one byte or opened with another key is refused, each with its own words. A manifest changed by hand is refused.
- A row added while the dump runs is in neither the counts nor the dump.
- After a restore: no old session or link works, no queued mail or newsletter goes out, an account erased after the copy is erased again.
- `restore` into a database with one table in it stops before it writes.
- A file changed is copied again; one deleted stays 30 days and then goes; a locked store's refusal doesn't fail the night.
- The worker's memory stays under 200 MB over the start while it copies a 2 GiB file.
- A test that can't run says "Couldn't test", never "Works".
- The page at 1440 and 390 px in both themes, axe clean.

## 8. For the owner, when a site turns it on

A second store is an account you open yourself. **Backblaze B2 is the suggestion:** it's a different company from both Railway and Cloudflare, the first 10 GB are free, then $6.95 a TB a month ([its prices](https://www.backblaze.com/cloud-storage/pricing), read 2026-12-29). Any S3-type store works. If the store can lock files for a set time, as [R2's bucket locks](https://developers.cloudflare.com/r2/buckets/bucket-locks/) do, a week's lock means that even someone holding the site's keys can't delete the newest copies.

## Changes after approval

Made while building it (decision 0126, the kernel's part):

- **`storage.put_back(file, data, public=)`** beside `list_files` and `read_range`: `files --to-storage` has to store a file as it was, and `put` refuses a key it didn't make and a file over the site's upload limit. `read_range` also takes the `etag` it's reading, so a file that changes halfway is started over and never half of each.
- **A module's `settle` may answer sentences,** what's left for a person to do, which `restore` prints with the kernel's own.
- **An account on its way out at the copy gets its 14 days again,** and one whose address wasn't confirmed its 7: its person may have signed in, or confirmed, since. Without this the first hour after a restore would delete them.
- **Go on** is on the Newsletter page and a "Needs you" item on the Dashboard, for whoever may send.

Made while building the module's backend (decision 0127 has each one's why):

- **Nothing in the store is ever written over,** so a store that locks what it holds takes every write. `erased.json` became one small sealed object for each account, and each version of a file has a name of its own.
- **The site's image has the Postgres tools of 16, 17 and 18,** not one version to choose: Railway gives new databases 18 now, and a number nobody set would have been the first night's failure.
- **More is written down:** each copy's name and how its files went, where each file's copy is and its hash, and whether staff were told (`backups_health`). A test that couldn't be run is a state of its own.
- **`backups.watch`,** hourly, notices a night when nothing ran at all.
- **A failed copy is tried again twice,** half an hour apart.
- **`files --to-storage --copy <copy>`** puts back the files of another day. `python -m backups key` makes the key.
- **`restore` runs the migrations the copy hadn't,** refuses a copy from newer code or a newer Postgres, and empties the database again if any step fails.
- **Two more answers:** 409 `backups.no_copy`, for a test of a copy that failed, and 404 `backups.copy_not_found`.
- **Every copy stays two days,** beside the 7, 4 and 3. With one kept a day, Back up now pressed after a mistake would have cleared that morning's copy, the last good one.
- **CI builds a new site's image,** with this module in it, on `main`'s pushes, weekly and by hand (`e2e.yml`'s `site-image`): nothing built it before a host did.
- **A test that died isn't running for good:** like a copy, it ends after seven hours. A copy that failed its test still counts as failed while it's tested again, so nobody hears that backups work before a test has said so.
- **The admin's page is 0.1.1,** in the third PR, as licensing's was. Backups sits right under the Dashboard in the sidebar, since it's about the whole site.

Tried by hand on a new site made with `mechframe new`, 2026-12-29, against an S3 server of its own (versitygw) and Postgres 16: 302 files, one of 2 GiB, copied and the copy tested in 24 seconds, the worker's memory 129 MB over its start at its highest (the limit in §7 is 200 MB). The database was then dropped and every file deleted. `restore` took 3 seconds and `files --to-storage` 17, every file's bytes were the same, the site started, and it made and tested its next copy.
