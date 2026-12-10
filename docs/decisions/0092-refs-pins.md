# 0092: A delete can't race a new reference: pins and deletes in `kernel.refs`

- **Date:** 2026-12-10
- **Status:** Decided; applied with its PR. The owner approved `dev plans/contracts/refs-delete-race.md` on 2026-12-10 ("Approve both"), as recommended: the kernel's transaction locks, in one PR with the four modules' patches.
- **Context:**
  - Hook 11's uses (decision 0081) let the module that owns a thing hold its delete while another module places it: media's videos and downloads' files read `kernel.refs.uses` and refuse a delete while there's any.
  - The read wasn't locked. A delete could read no use while shop's save, having found the file with `refs.find`, was writing a variant that delivers it; both committed, and a buyer could pay for a file that was gone (downloads then logs `downloads.file.missing`). Decisions 0081 and 0088 left it "for the kernel's `refs` to close for all of them" (#221's review).
  - Modules never import each other, so the two sides can only meet in the kernel.
- **Decision:**
  1. **A pin:** `refs.find(db, type, ids, *, pin=False)`. With `pin`, each thing is locked, shared, before its source is asked, until the transaction ends. Pins never wait for each other.
  2. **A delete's lock:** `refs.uses(db, type, ids, *, deleting=False)`. With `deleting`, each thing is locked alone before the pointers are asked, so it waits for every pin held and then, under READ COMMITTED, reads each one's committed use; a pin asked meanwhile waits for it, then finds the thing gone.
  3. **The lock:** `pg_advisory_xact_lock_shared` / `pg_advisory_xact_lock` on `(refs.LOCK_CLASS, refs.lock_key(type, id))`: `LOCK_CLASS = 84712036`, the kernel's next free class, and `lock_key` the crc32 of `type:id`, as `kernel.search` makes one. Taken in the keys' order, so two calls locking the same things never deadlock, and only after the checks (`UnknownType`, `MAX_IDS`, the type's shape), so a refused call holds nothing. Two things that share a key only queue behind each other.
  4. **The rules (SPEC section 6):** a module that gives `USES` MUST check each thing it newly stores with `find(..., pin=True)`, in the transaction that stores it; a module that holds a delete MUST lock its own row, then read `uses(..., deleting=True)` in the transaction that deletes. A read for display passes neither and takes no lock.
  5. **The modules:** shop 0.1.4 pins what a product is about and what its variants deliver; featured 0.2.3 pins what a player places; media 0.2.5 locks a video's delete; downloads 0.1.3 locks a file's delete, and its Known limit goes.
- **Alternatives:**
  - Row locks through each source (`Source.find(..., lock=)` taking `FOR KEY SHARE`). Not taken: it changes `refs.Source`'s signature in all eight modules that give sources, or leaves the race open behind a default that doesn't lock.
  - Leaving the race and guarding its harm (shop refusing a checkout for a gone file). Not taken: the race stays, and every pair of modules handles its own harm.
  - SERIALIZABLE transactions with retries. Not taken: the site runs READ COMMITTED, and a retry machine for two calls is more than they need.
  - A lock on every `find`. Not taken: display reads would take locks and wait for nothing.
- **Consequences:**
  - A holder's delete is safe only against pointers that pin: a site that upgrades media or downloads keeps the race with featured older than 0.2.3 or shop older than 0.1.4, and nothing refuses that pair, since a manifest's `conflicts` names modules, not versions. Each holder's `MODULE.md` names it as a Known limit, and a site upgrades the pointers with the holders (CodeRabbit on #240).
  - Postgres doesn't enforce the rules: a module that forgets the flag is unguarded. Each pointer's and holder's tests check that its save or delete holds the lock, and `skills/module-contract-lint` names the rule; the owner's account copy of the skill waits for the next skill batch (`docs/SKILL-BACKLOG.md`).
  - At most 200 locks a call go into Postgres's shared lock table, freed at the transaction's end.
  - media's images are untouched: `media_use` already guards them with a `RESTRICT` foreign key, outside hook 11.
  - A site takes the kernel from this release with these four patches (`mechframe upgrade kernel`), since they pass the new flags.
  - `kernel/tests/test_refs.py` now always puts back the registry that stood before each test (memory: an empty install wiped a session's app).
- **See:** `dev plans/contracts/refs-delete-race.md`; decisions 0072, 0081 and 0088.
