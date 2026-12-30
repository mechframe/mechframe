# backups

Copies a site's database and files to a second store every night, encrypted, and proves every week that a copy restores. The contract is `dev plans/contracts/backups.md`; decision 0127 records the module and what differs from the contract. **0.1.0 is the backend and the command:** the admin's page, `/admin/backups`, comes in 0.1.1, so take the two together.

## What it does

**The nightly copy,** 08:15 UTC. The whole database goes through Postgres's own `pg_dump`, encrypted before it leaves the site and never written to its disk. The rows of each table are counted at the same instant. A signed manifest goes last, and a copy without one isn't a copy. A copy that fails is tried again twice, half an hour apart.

**The files,** right after it. Every file in the site's private and public buckets is copied once, and again only when it changes, with the ones put there by hand. Unfinished uploads and export ZIPs aren't: they go in days by design. Files are read and sent 16 MB at a time, so their size doesn't matter. The first night copies them all, for as many hours as it takes.

**What stays.** The last 7 daily, 4 weekly and 3 monthly copies, every copy for its first two days (so pressing Back up now after a mistake never costs the night's copy from before it), and a file for 30 days after the site deletes or replaces it. A store that won't give something up because it's locked is asked again the next night.

**The weekly test,** Sundays and after the first copy. The newest copy is restored into a database of its own on the site's server, each table's rows and the migrations are compared with the manifest, 20 files are read back, and the database is dropped. A test that can't be run says why and never counts as passed.

**Telling people.** Whoever holds `backups.backup.manage` gets one email when copying starts failing and one when it works again. Failing means no copy has worked for 36 hours, the last test failed, or files have gone uncopied that long. The Dashboard says it too, and warns when the copies sit in the same storage account as the site's files.

**Encryption.** AES-256-GCM in chunks of 1 MiB, with a key made from `BACKUPS_KEY` and a salt of each copy's own. A copy that's cut short, reordered, changed by a byte or opened with another key is refused, each in its own words. The store sees no file's name, no address and no row; the manifest holds the tables' names and how many rows each has.

**Bringing the site back** is a command, never a button: either a download or a restore button would hand the whole database to a stolen staff session.

| Command | What it does |
| --- | --- |
| `python -m backups key` | Makes a `BACKUPS_KEY` |
| `python -m backups list` | The copies in the store, newest first |
| `python -m backups restore <copy> --into <DATABASE_URL>` | Puts a copy in an empty database and makes it safe to start on. It refuses a database with anything in it, and there's no option to override that |
| `python -m backups files --to-storage [--copy <copy>]` | Puts back each file the site had at that copy and no longer has. A file that's there is never touched |

After a restore, every session and one-time link is over, jobs that were waiting are held for staff, newsletters wait for Go on, and each account erased since the copy is erased again (`kernel.recovery`, decision 0126). The command prints what's left for a person.

## Use when / avoid when

- Use when: the site holds anything its owner can't lose, such as accounts, orders, songs or pictures.
- Use when: the host's own backups sit in the same account as the site, or leave its files out.
- Use when: someone has to be able to say the copies work, and not only that they ran.
- Avoid when: one deleted post or an older version of a page has to come back. A copy brings back the whole site.
- Avoid when: the site has to go back to any minute of the day. Use the host's point-in-time recovery, beside this.

## What it adds

- **Routes**, under `/api/backups`: `GET /admin/status` and `GET /admin/copies` (50 a page) for `backups.backup.read`; `POST /admin/copies` (202, a copy now) and `POST /admin/copies/{copy_id}/test` (202) for `backups.backup.manage`. Refusals: `backups.not_set_up`, `backups.busy`, `backups.no_copy` (409) and `backups.copy_not_found` (404).
- **Tables:** `backups_copy`, `backups_file`, `backups_erased` and `backups_health` (migration `backups_0001`, branch `backups`).
- **Permissions:** `backups.backup.read` and `backups.backup.manage`, both admin.
- **Jobs:** `backups.nightly` and `backups.watch` (hourly) by the clock; `backups.copy`, `backups.files`, `backups.test` and `backups.erased` when asked for.
- **Email and notifications:** `backups.failing`, `backups.working`.
- **Dashboard:** the setup step `backups.store`, and `backups.failing` and `backups.same_address` under Needs you.
- **Audit log:** each copy or test asked for, each test's result, and each restore.
- **Admin page:** `/admin/backups`, Backups under the Dashboard in the sidebar (slot `nav.admin`): how the copies are doing, the copies, Back up now and Test the newest copy. No events.
- **Export and erase:** nothing to export. An erased account's id is noted, here and in the store, so a copy made before it is restored without that person. The id goes once no copy is older than the erasure.

## Settings and env vars

| Setting | Default | |
| --- | --- | --- |
| `daily`, `weekly`, `monthly` | 7, 4, 3 | How many of each are kept |
| `files_days` | 30 | How long a file's copy stays after the site deleted or replaced it |
| `test_max_mb` | 2048 | The largest database the weekly test restores: it needs that much room again |

Six variables, typed into the host by the site's owner. All but the region are needed, and until then the module does nothing but say so.

| Variable | |
| --- | --- |
| `BACKUPS_ENDPOINT_URL` | The second store's S3 address, `https://` |
| `BACKUPS_REGION` | Its region; `auto` when blank |
| `BACKUPS_BUCKET` | A private bucket used for nothing else. The site won't start on one of its own |
| `BACKUPS_ACCESS_KEY_ID`, `BACKUPS_SECRET_ACCESS_KEY` | A key for that bucket alone, able to read, write, list and delete |
| `BACKUPS_KEY` | What the copies are encrypted with, from `python -m backups key` |

**Keep `BACKUPS_KEY` and `ENCRYPTION_KEYS` somewhere that isn't the host,** such as a password manager. No copy opens without the first. Without the second, what the site sealed (saved API keys, for one) can't be read once it's back.

## Install notes

`mechframe add backups`. Then:

1. **Postgres's client tools,** of the database's own major version. A new site's `Dockerfile` has 16, 17 and 18. An older site's gets this, after its `ENV`, and `/app/backend/modules` at the end of its `PYTHONPATH`:

   ```dockerfile
   RUN apt-get update \
       && apt-get install -y --no-install-recommends ca-certificates postgresql-common \
       && /usr/share/postgresql-common/pgdg/apt.postgresql.org.sh -y \
       && apt-get install -y --no-install-recommends \
           postgresql-client-16 postgresql-client-17 postgresql-client-18 \
       && rm -rf /var/lib/apt/lists/*
   ```

2. **A second store,** with another company than the site's files. Any S3-type store works. On Backblaze B2, whose buckets keep every version unless told otherwise, set the bucket's lifecycle to "Keep only the last version of the file", or what the module clears stays there; the region is the middle of the address (`us-west-004` in `s3.us-west-004.backblazeb2.com`).
3. **The variables above,** then a redeploy. In the shell of the service, `python -m backups list` says whether the store answers.
4. **The first copy** comes that night, or now, with Back up now on the Backups page.

If the store can lock what's in it for a set time, a week's lock means that even someone holding the site's keys can't delete the newest copies.

**If the site is lost:**

1. Make a new, empty Postgres of the same major version or later. Don't point the site at it yet: its first deploy would fill it, and a restore refuses a database with anything in it.
2. Where the site's code, its variables and Postgres's tools are (the service's own shell, or the site's folder on a computer, with `backend` and `backend/modules` on `PYTHONPATH`), run `python -m backups list`, then `restore` with the new database's address.
3. If the files are gone too, make the buckets, set the storage variables and run `python -m backups files --to-storage --copy <copy>`, before the site starts.
4. Point the site's `DATABASE_URL` at the new database and deploy. Then work through what the command printed.

Do it once before it's needed, into a second database beside the live one.

## Extension points

- `backups.public.latest(db)`: when the last copy that worked was made, and when one last passed its test.
- A module with something that mustn't run twice after a restore gives a `recovery.py` (hook 13). One that's gone wrong stops the restore and is named.
- `public.ts` offers nothing.

## Known limits

- One hour of the night for every site, 08:15 UTC, and no going back to any minute between two copies.
- The host's variables aren't copied.
- An erased person is still in the copies made before, sealed, until those are past their keep: about 90 days with the defaults. The site's privacy page should say so. They don't come back with a restore.
- The test needs a database user that may create a database, and as much free disk as the database takes.
- After a restore, the next night copies every file again.
- A database with more than one site in it is copied and restored whole.
- Orders paid after the copy are in Stripe and not in the restored site: a person compares the two.

## Source and license

New code for MechFrame, written to `dev plans/contracts/backups.md`. The owner's code, proprietary (decision 0008). It runs PostgreSQL's `pg_dump` and `pg_restore` (PostgreSQL License), which the site's image installs, and encrypts with `cryptography`, already the kernel's.
