---
feature: Hook 11's delete racing a new reference: pins and deletes in `kernel.refs` (decision 0092)
status: approved
approved: 2026-12-10, the owner ("Approve both", as recommended)
plan: `dev plans/done/2026-12-08-side-lane-m28-community-then-221.md`, job 2 (#221's first kernel contract)
pr: — (read from GitHub just before the push)
---

# Contract: a delete can't race a new reference

## 1. Goal

A module's thing that another module uses can never be deleted while that use is being saved. Today a holder's delete reads `refs.uses`, sees nothing, and deletes, while a pointer's save has checked the thing with `refs.find` and is writing its reference. Neither waits for the other, so both commit, and the reference points at nothing. For example, shop sells a variant whose file downloads has just deleted: the buyer pays and gets nothing, and downloads logs `downloads.file.missing`. Decisions 0081 and 0088 left this "for the kernel's `refs` to close for all of them". After this change, the two operations queue: whichever starts second waits, then sees what the first did.

## 2. Interfaces

Two keyword flags on the calls the two sides already make. Nothing else in hook 11 changes.

- **The pointer's side, when saving:**
  ```python
  async def find(db, type: str, ids: Iterable[uuid.UUID], *, pin: bool = False) -> dict[uuid.UUID, Ref]
  ```
  `pin=True` takes a shared transaction lock on each `(type, id)`, in sorted id order, before it asks the source. Each thing stays pinned until the transaction ends: no delete can pass it in the meantime. Pins don't block each other, so two saves never wait on one another. The checks run before any lock is taken: `UnknownType`, and `ValueError` past `MAX_IDS`.
- **The holder's side, when deleting:**
  ```python
  async def uses(db, type: str, ids: Iterable[uuid.UUID], *, deleting: bool = False) -> dict[uuid.UUID, list[Use]]
  ```
  `deleting=True` takes the exclusive transaction lock on each `(type, id)`, in sorted id order, and only then reads the pointers. It waits for every pin already held. Under READ COMMITTED, its read then sees each pin's committed reference. A save that starts afterwards waits for the delete, and its `find` then finds the thing gone.
- **The lock:** `pg_advisory_xact_lock_shared` / `pg_advisory_xact_lock` on `(refs.LOCK_CLASS, key)`. `LOCK_CLASS = 84712036` (the kernel's next free class). `key` is the crc32 of `type:id`, made as `kernel.search`'s `lock_key` makes it. Two ids that share a key only queue behind each other; nothing is refused. Locks end with the transaction, and with a savepoint that is rolled back.
- **The rules (SPEC section 6's `refs` row):**
  - A module that gives `USES` MUST pass each thing it newly stores through `find(..., pin=True)`, in the transaction that stores it.
  - A module that holds a delete while there's a use MUST lock its own row first (`FOR UPDATE`, as media and downloads already do), then read `uses(..., deleting=True)` in the transaction that deletes.
  - Reads for display ("Used in", a page showing what it places) pass neither flag and take no lock.

## 3. Data

None: no table, no column, no migration. The locks live only in Postgres's lock table.

## 4. Files

- `kernel/backend/kernel/refs.py`: `LOCK_CLASS`, `_lock(db, type, ids, *, shared)`, and the two flags. The docstring gains the rule.
- `kernel/tests/test_refs.py`: the kernel's tests (§7).
- **The pointers:**
  - shop 0.1.4: `service._found(..., pin=True)` in `_check_about` and `_check_delivers`.
  - featured 0.2.3: `_look_up(..., pin=True)` in `_check_items`.
- **The holders:**
  - media 0.2.5: `videos.used_in(..., deleting=True)` in `videos.delete`.
  - downloads 0.1.3: `_uses_of(..., deleting=True)` in `delete_file`.
- Each module's tests, `CHANGELOG.md` and version. The generated files are made again: each module's `openapi.json` version, `catalog.json` and `docs/HOST-VARIABLES.md`.
- `modules/_template/backend/my_module/refs.py`'s comment.
- `SPEC.md` (section 6's `refs` row, section 7's hooks index row, the change log); `docs/decisions/0092-refs-pins.md`, with its README row; `docs/progress.json`, rows only.

## 5. Conventions this follows

- `CLAUDE.md`'s Rules (tests first, one PR, the spec as the contract).
- `kernel.search`'s `_hold` (a shared lock on the type, an exclusive one on the item). `kernel.settings`, `kernel.taxonomy` and `kernel.modules` (`LOCK_CLASS`, transaction locks).
- Memory "Race tests that really race": two sessions, probe with a try-lock, then kill the mutant.

## 6. Non-goals

- media's images: `media_use` already guards them with a `RESTRICT` foreign key, outside hook 11.
- A pointer that gives no `USES` (comments, reactions, community, discography's member link, roster): no holder guards against it. A gone thing shows as gone, as today.
- A thing switched off with its module, rather than deleted. Unchanged.
- Making every display read take a lock: that would cost locks and add waiting for nothing.
- SERIALIZABLE transactions, or a retry machine.

## 7. Acceptance

- **`kernel/tests/test_refs.py`, against real Postgres:**
  - `find(pin=True)` leaves another connection's `pg_try_advisory_xact_lock(84712036, key)` false and its `_shared` true until the commit.
  - `uses(deleting=True)` leaves another connection's `_shared` try false.
  - The real race, two sessions, with a test pointer that stores uses in a test table:
    - pin first, then a delete waiting: after the pin's commit, the delete reads the new use;
    - delete first, then a pin waiting: after the delete's commit, the pin's `find` finds nothing.
  - `UnknownType` and `ValueError` raise before any lock is taken.
  - Each lock test is checked with a mutant: the flag ignored fails it.
- **Each module, one test per path, against real Postgres:** its save or delete runs uncommitted, and a second connection's try-lock is refused.
  - shop: a variant delivering a file; a product about a thing.
  - featured: a placement.
  - media: a video's delete.
  - downloads: a file's delete.
  - Each is checked with the flag removed.
- **The targeted set:** the four modules' tests, `tests/`, `kernel/tests/contract/`, ruff, black, mypy. Vitest is unaffected.

## 8. Open questions

Answered by the owner, 2026-12-10 ("Approve both"), as recommended: (A) the kernel's transaction locks, in one PR with the four modules' patches. The options as they were put:

1. **Close the race where?**
   - **(A) Kernel transaction locks on `(type, id)`, as written. Recommended.**
     - Pros: only `refs.py` and four one-line calls change. No migration. Every holder and pointer present and future uses the same two flags, and saves never wait on each other.
     - Cons: Postgres doesn't enforce it, so a module that forgets the flag is unguarded. The module tests and SPEC's MUSTs catch that, a check in code doesn't. Locks go into Postgres's shared lock table: at most 200 per call, fine at this site's scale.
   - **(B) Row locks through the source:** `Source.find(db, ids, *, lock)` takes `FOR KEY SHARE` on its rows, and a holder's `FOR UPDATE` already conflicts with it.
     - Pros: the database's own row locks, no key space.
     - Cons: it changes `refs.Source`'s signature for every source in eight modules. Either one PR touches them all, or a default that doesn't lock leaves the race silently open.
   - **(C) Leave the race, and guard its harm:** shop refuses a checkout for a variant whose delivered file is gone.
     - Pros: one small shop patch.
     - Cons: the race stays, and every other pointer and holder pair handles its own harm.
2. **One PR or two?**
   - **One PR, the kernel's change with the four modules' patches. Recommended.**
     - Pros: the race closes in one landing.
     - Cons: it touches four modules, so a lane working in one of them must merge it first.
   - **Two PRs, the kernel first and the modules after.**
     - Pros: smaller diffs.
     - Cons: between the two landings, the flags exist but nothing calls them.
   - Either way, each module takes its next patch number when the PR is built (shop 0.1.4 today, unless the main lane's board work takes it first).

## Changes after approval

- **2026-12-10, in the build:** the locks are taken in their keys' order rather than the ids', since the key is what's locked: every call then takes them in one order, and two ids that share a key are one lock. `refs.lock_key(type, id)` is public beside `refs.LOCK_CLASS`, so each module's test probes the lock the contract names. `docs/progress.json` is left to the main lane, as side-lane PRs leave it. Contract change: the lock order.
