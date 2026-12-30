# 0126: A restored site settles before it starts (hook 13), and storage reads a bucket as a whole

- **Date:** 2026-12-29
- **Status:** Decided; applied with its PR. The owner approved `dev plans/contracts/backups.md` on 2026-12-29, whose first PR this is.
- **Context:**
  - The `backups` module (the next PR) keeps a copy of a site's database and files with another company, and one command puts it back. What comes back is a photo of the day it was made, and the site believes it: it would sign in sessions ended since, take links already used, send its queued mail and a scheduled newsletter a second time, and hold again the data of people who asked to be forgotten.
  - Each of those lives somewhere else: sessions, links, jobs and accounts in the kernel, the newsletter in campaigns, whatever comes next in its own module. The one restoring can't know them all, and a module may name no kernel table (decision 0105).
  - A host's own backup, put back by hand, brings back the same trouble. So the answer belongs to the kernel, not to the `backups` module.
  - Copying a site's files needs three things storage couldn't do: say what's in a bucket, read a big file a piece at a time, and store one again as it was.
- **Decision:**
  1. **`kernel.recovery.settle(db, copied_at, *, erased=())`** makes a restored database safe to start on, in the caller's one transaction, before anything else runs on it. The kernel's part comes first, in this order:
     1. every job still to run is held, `jobs.hold`: failed as `HeldByRestore` with its payload kept, so the System page offers Retry and Discard on each;
     2. every session ends, each account's epoch raised with it, and every one-time link and code the site sent is used up. A second factor comes back as it was at the copy, its recovery codes with it, one used since too: it works only with the password, and voiding them all would lock out whoever lost their phone. The restore says to make new ones;
     3. each account in `erased` that the copy still holds is erased as `kernel.delete_accounts` does it, with no second mail and `{"again": true}` on its entry in the log. It comes after the jobs are held, so `auth.user.deleted` is still delivered to the modules that listen;
     4. an account that was on its way out at the copy gets its 14 days again, and a mail saying so if its address is confirmed; one whose address wasn't confirmed gets its 7 days again. Its person may have signed in, or confirmed, since the copy, and the copy can't know.
  2. **Hook 13, a module's `recovery.py`:** `async def settle(db, copied_at) -> Sequence[str] | None`. It makes safe what the module would do twice or wrongly on old data, and never commits. It may answer plain sentences, with no name or address in them, for whoever is restoring. Every installed module's runs, on or off, in id order, after the kernel's; the start refuses one that isn't `async def`. A module that gives none loses nothing.
  3. **It says what it did:** `Settled`, in counts, and `left`, the sentences for a person, the kernel's own first (roles taken away since are back, everyone signs in again). One entry in the audit log, `kernel.recovery.settled`, with the counts. A module's part that raises stops all of it: `SettleFailed` names the module and nothing it read, and the site must not start on that database.
  4. **Storage gains `list_files`, `read_range` and `put_back`,** and `head` takes any key a bucket can hold. `read_range` given an `etag` answers None once the file at the key is another one, so a file read in pieces is never half of each. `put_back` stores a file with the type and download header `head` said it had, at any size, and shows it inline only if its bytes match its type, as `put` does.
  5. **campaigns 0.1.6 fills the hook.** An email scheduled or half sent goes back to a draft, and all sending waits (`campaigns_hold`, `campaigns_0002`) until someone who may send presses Go on, since anyone who unsubscribed after the copy reads as subscribed again. A half-sent one keeps its recipients, so whoever had it by the copy isn't sent it twice.
  6. **`Attention`'s action may be a button** (`onPress`) as well as a link, for campaigns' Go on.
  7. **The kernel is `0.1.0-dev.13` and the spec is 1.2,** a minor: it adds, and breaks nothing. A module that gives a `settle`, or uses any of these, requires `^0.1.0-dev.13` (`tests/test_kernel_requires.py`).
- **Alternatives:**
  - **An event, `kernel.site.restored`.** Rejected: an event is delivered by a job after the commit, so the site would run on the old data meanwhile, and an error would be one more failed job, not a stop.
  - **Deleting the old jobs.** Rejected: some never ran, such as an order's receipt, and only a person can tell which. Held, each can still be looked at.
  - **Leaving the hook to the `backups` module.** Rejected: campaigns would then need `backups` to be safe after a host's own backup is put back.
  - **Treating everyone as unsubscribed after a restore.** Rejected: it would lose the whole list to protect the few who left since. A hold with a person's yes keeps both.
  - **Giving `put` the wider key and size.** Rejected: `put` is for what people upload, and its limits are there for that.
- **Consequences:**
  - What the copy can't know stays a person's: roles and suspensions changed since, orders paid since, people who unsubscribed since. The restore prints those.
  - A module written from here on that sends, charges or expires anything on a schedule answers for a restore in its `recovery.py`. `modules/_template` has the stub, and `module-contract-lint` asks.
  - social needs none: it posts only when a person presses the button.
- **See:** `kernel/backend/kernel/recovery.py`, `storage.py` and `jobs.py`; `modules/campaigns/backend/campaigns/recovery.py`; `kernel/tests/contract/test_hook_recovery.py`; SPEC sections 4, 6 and 7; decisions 0032, 0035, 0052, 0096, 0102, 0105 and 0115.
