# 0127: backups 0.1.0, a sealed nightly copy with another company, proven by restoring it

- **Date:** 2026-12-29
- **Status:** Decided; applied with its PR. The owner approved `dev plans/contracts/backups.md` on 2026-12-29. What differs from the contract is below.
- **Context:** A host's own backups sit in the same account as what they back up, go with the volume, and leave out the buckets, where every song, picture and video is. A copy nobody has restored is a guess. And whoever can fetch or restore a copy from the admin has the whole database.
- **Decision:**
  1. **Postgres's own tools make and load the copy,** `pg_dump` and `pg_restore` of the database's own major version. The counts are taken in the transaction whose snapshot `pg_dump` is given, so the two are of one instant. Their messages are thrown away, since they can hold a row or an address: the exit code is kept, in our words. The password goes by the environment. The site's image has the tools of 16, 17 and 18, since hosts give any of the three (Railway's Postgres is 18 now), so there's no number to pick.
  2. **Sealed before it leaves,** in a format of its own (`seal.py`): AES-256-GCM in frames of 1 MiB, each bound to the object's name, its number and whether it's the last, under a key made by HKDF from `BACKUPS_KEY` and the object's own salt. A copy cut short, reordered, changed, renamed or opened with another key fails, each with its own words. The store learns how many files there are and how big, and no name.
  3. **The manifest is last and signed.** A folder without one is no copy. It holds versions, migration heads, each table's count, the size and the hash.
  4. **Nothing in the store is ever written over.** Each version of a file, each mark that a file is gone and each erased account is an object of its own, its time in its name. So a store that locks what it holds takes every write, and the files a site had on any day are read from the names alone, with no database.
  5. **A test is a restore,** in a database of its own on the site's server, compared count by count and dropped. One that couldn't be run is `unable`, never passed.
  6. **Bringing a site back is a command,** where the code and the variables are. It refuses a database with anything in it, a copy from newer code or a newer Postgres, and empties the database again if any step fails. It runs the migrations the copy hadn't, then `kernel.recovery.settle` (decision 0126).
  7. **A failure is told once,** and its end once: whether staff know is a row, so a restart doesn't tell them again.
- **What differs from the contract:**
  - `erased.json` is one small sealed object for each account, by item 4.
  - `backups_copy` has the copy's `name`, the first try's on each after it (`again_of`), and how its files went (`files_at`, `files_reason`), `backups_file` where its copy is and its hash (`stored_as`, `sha256`), `backups_erased` whether the store was told (`stored_at`). A fourth table, `backups_health`, holds whether staff know.
  - An hourly job, `backups.watch`, notices a night when nothing ran at all, which the nightly job can't.
  - Two more refusals, `backups.no_copy` (409) and `backups.copy_not_found` (404).
  - `files --to-storage` takes `--copy`, for the files as they were on another day. By default it's the newest copy's.
  - A failed copy is tried again twice, half an hour apart, each try a row of its own.
  - A file that changes while it's being read is looked for again in the same run, three times in all. One that never holds still counts as not copied, and the page says so.
  - Every copy stays for two days, beside the 7 daily, 4 weekly and 3 monthly. One a day alone meant that Back up now, pressed after a mistake, cleared that morning's copy, the last good one. Found by restoring a real site by hand.
  - A run over the files begins at the start of the list each time, passing over what's copied, rather than keep its place.
  - The restore forgets what the site knew of its files' copies, so the next night copies them all again. The store has moved on since the copy, and a file deleted meanwhile would be taken for one that's still there.
  - The image has three versions of the tools, not one to choose, and no `POSTGRES_MAJOR`.
- **Alternatives:**
  - **Writing the dump ourselves, table by table.** Rejected: types, sequences, constraints and extensions are Postgres's to know, and `pg_dump` is what every guide restores from.
  - **An archive tool (restic, Borg, pgBackRest, WAL-G).** Rejected: another binary and format to keep on every host, and the last two need the database server's own disk.
  - **age or GnuPG for the sealing.** Rejected: a binary more, for what `cryptography`, already pinned, does in a page.
  - **The store's own encryption.** Rejected as the only one: the store holds that key.
  - **`list` and `restore` by HTTP.** Rejected (contract): a stolen staff session would be enough.
  - **Keeping the original names in the store.** Rejected: a file's name can hold a person's, and the store is another company's.
- **Consequences:**
  - The image grows by about 35 MB.
  - A site whose Postgres is newer than 18 adds a package to its `Dockerfile`, and the failing copy's words say which.
  - `BACKUPS_KEY` lost is every copy lost. The page and the command both say to keep it off the host.
  - An erased person stays in the sealed copies until those are past their keep.
- **See:** `modules/backups/MODULE.md`; `modules/backups/backend/backups/`; `tests/test_backups_round_trip.py`; decisions 0032, 0035, 0037, 0052, 0105, 0115 and 0126.
