# 0105: A module reads accounts and roles through the kernel, `kernel.people`

- **Date:** 2026-12-12
- **Status:** Decided; applied with its PRs. The owner picked the job ("Account reads", as recommended) and approved the contract with media's upload check in it ("Approve, include it"). The contract is `dev plans/contracts/kernel-people.md`.
- **Context:**
  - SPEC 6 says a module imports only from the kernel's public surface. Eight modules went round it, declaring the kernel's tables by hand: all eight `auth_user`, five of them the role tables, and media the upload tickets too.
  - A renamed column would break them only when the query ran. blog, portfolio and roster each kept a copy of the rule for who holds a permission.
  - The freeze (decision 0091) would make those columns a promise nobody wrote down.
- **Decision:**
  1. **`kernel.people`,** public, only reads: `by_ids`, `at_address` (a confirmed address alone), `can`, `holding` and `roles`.
  2. **`people.accounts` and `people.holders(*roles)`** are for a module's own query, where a page is sorted or searched by a person's name.
  3. **Six columns are the promise,** `Person`'s: id, display name, address, when it was confirmed, status, and when the account was made. Never the password hash, the session epoch or a time-out.
  4. **`holding` is the one rule for who holds a permission:** an active owner, or an active account with a role that grants it. `notifications.notify_holders` uses it.
  5. **`uploads.key_of(db, ticket_id, module=, by=)`** answers what a person's ticket is for, so media needn't read the tickets.
  6. **`tests/test_private_tables.py` holds it:** no module's code names a kernel table, a foreign key to `auth_user` aside (SPEC 10). Its `WAITING` list names the seven modules the second PR moves, and empties with it.
- **Alternatives:**
  - **Functions only, with no `accounts` to join.** Not taken: a page of grants sorted or searched by name can't be cut in Python without reading every row.
  - **Exporting the `User` model.** Not taken: it makes every column the promise, the password hash's among them, and a module could write through it.
  - **Database views.** Not taken: a migration and a second place to keep the columns, for what one `select` does.
  - **Leaving it to the freeze.** Not taken (the owner).
- **Consequences:**
  - The kernel may rename or split its account tables while `Person`'s six columns hold.
  - Nothing a route answers changes.
  - A module that calls it requires the kernel build that added it (decision 0102).
- **See:** `dev plans/contracts/kernel-people.md`; decisions 0059, 0080, 0091, 0101 and 0102.
