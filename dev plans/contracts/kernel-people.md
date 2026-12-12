---
feature: "Modules read accounts and roles through the kernel: `kernel.people` (decision 0105)"
status: approved
approved: 2026-12-12, the owner ("Account reads", as recommended; then "Approve, include it": media's upload check too)
plan: `dev plans/2026-12-12-side-lane-m31-owner-picks.md`, section 4
pr: #252 (the kernel and community); the second is read from GitHub just before its push
---

# Contract: `kernel.people`

## 1. Goal

No module names one of the kernel's tables, the account ones above all. Each asks the kernel's public surface instead, as SPEC 6 says it must, so the kernel can change those tables without breaking a site. This comes before v1.0 because the freeze (decision 0091) makes today's table columns a promise nobody wrote down.

Today eight modules declare the tables by hand (`sa.table("auth_user", ...)`), where a renamed column fails only when the query runs:

| What they ask | Modules |
| --- | --- |
| Names, addresses and status, by id | all eight: blog, comments, community, downloads, media, pages, portfolio, roster |
| Who holds a permission | blog, portfolio and roster, each with its own copy of the rule |
| Which roles an account holds, and their names | comments, community |
| The account at a confirmed address | downloads |
| Accounts joined to the module's own rows, to sort or search by name | community, downloads, roster |

media also reads the kernel's upload tickets (`kernel_upload`), to check that a cancelled upload belongs to the video being replaced.

**Nothing a person sees changes.** Every route answers what it answers now.

## 2. Interfaces

`kernel/backend/kernel/people.py`, public as `kernel.people`. It only reads.

```python
@dataclass(frozen=True)
class Person:      # id, display_name, email, email_verified_at, status, created_at
    active: bool   # status == "active"
    verified: bool # email_verified_at is set

async def by_ids(db, ids) -> dict[UUID, Person]             # any status; an id with no account is left out
async def at_address(db, address) -> Person | None          # the account whose confirmed address it is
async def can(db, user_id, permission) -> bool              # the rule require_permission uses
async def holding(db, permission, ids=None) -> list[Person] # active owners, and active holders of a role that grants it
async def roles(db, ids) -> dict[UUID, dict[str, str]]      # each account's roles, {id: name}

accounts: Subquery                # Person's six columns, for a module's own join
def holders(*roles) -> Select     # the ids holding any of these roles, for a module's own filter
```

```python
# kernel/backend/kernel/uploads.py, beside begin, finish and cancel
async def key_of(db, ticket_id, *, module, by) -> str | None  # the key a person's ticket of this module's is for
```

- **`holding` is `notify_holders`' rule,** moved to one place that both use.
- **`accounts` is for joins only:** a page sorted or searched by name can't be cut in Python. Its six columns are the promise, not the table's. The password hash, the session epoch and the time-out aren't in it.
- **A name shown to the public** stays each module's own choice ("A member", a display name, never an address).

## 3. Data

None: no migration, and no new column or index.

## 4. Files

Two PRs, each landing whole:

1. **The kernel and community,** which reads the most: `people.py`, `uploads.py`, `kernel/__init__.py`, `notifications.py`, `kernel/tests/test_people.py`, `test_uploads.py`, community's `service.py` and `dms.py`, `tests/test_private_tables.py` (the guard, naming the modules still to move), SPEC 6 and the change log, and decision 0105. With it, a test fix: `conftest.py` gives the test Postgres 20 seconds to answer, not 3, since a busy machine skipped every database test without a word.
2. **The other seven modules,** which empties the guard's list.

Each module gets a patch bump and requires the kernel build that adds this, with that build's row in `ADDED` (decision 0102). That build is `0.1.0-dev.2`, and the main lane's invites take the next one (agreed between the lanes, 2026-12-12).

## 5. Conventions this follows

SPEC 6 (the public surface), 10 (a module's foreign key to `auth_user` stays allowed) and 14.8 (who holds what); decisions 0059, 0101 and 0102.

## 6. Non-goals

- **Writing to an account,** a profile, or a people picker in the web.
- **Any change to the tables,** or to who may see an address.
- **Permissions on one resource** (`can`'s overrides): no module reads those.

## 7. Acceptance

1. The guard fails on today's code, naming the eight modules, and passes with an empty list after the second PR.
2. `test_people.py` covers each function: a suspended account, one with no name, an owner without the permission's role, a role that grants it, an unconfirmed address, an id with no account, and no ids at all. `test_uploads.py` covers `key_of` for another person's and another module's ticket.
3. Every module's existing suites pass with no change to what they expect.
4. Listing pages make no more queries than now (counted for downloads' grants and community's picker).
5. CI and the end-to-end suite are green on both PRs.

## 8. Open questions

None: the owner included media's upload check (2026-12-12), so the guard covers every kernel table.
