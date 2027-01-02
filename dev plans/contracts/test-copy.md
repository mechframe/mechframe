---
feature: test-copy 0.1.0, a private copy of a live site to try an update on
status: built, 2027-01-02, as it stands here; the owner reviews it with its pull request
approved: 2026-12-30, the owner rated the module; 2027-01-02, asked for the roadmap's next modules. The choices below are this contract's own (§8)
plan: docs/plans/module-roadmap.md, Care, 3rd
---

# Contract: `test-copy`

## 1. Goal

Before an update goes on a live site, somebody tries it on that site's own content: its posts, its products, its orders, as many and as odd as they are. None of its people are in the copy, and nothing that's done there reaches one.

**What MechFrame already does,** and this doesn't do again: `backups` keeps the real site, sealed, to bring it back. `python -m app.seed` fills a new site with made-up content.

## 2. What the kernel does: hook 21 and what a copy may not do

An addition, SPEC 1.34, decision 0168, `0.1.0-dev.39`.

**Making people up.** A module's `privacy.py` gives `MADE_UP`, `{table: {column: stand-in}}`, from `kernel.made_up`:

| Stand-in | What's there in a copy |
| --- | --- |
| `kept("title", "slug")` | The same: the site's own words, a state, a key of the site's |
| `EMAIL` | A made-up address at `example.invalid`, the same one for the same person in every table |
| `name_by("user_id", "email_normal")` | A made-up name, the same one for the same person: known by the first of those columns that's filled |
| `WORDS` | Words that say nothing, as long as the real ones |
| `html_of("body")` | The made-up words of that column, as HTML |
| `CODE`, `code_like("LIC-????")` | Another key or number of the same length or shape: a link made with the real one opens nothing |
| `BLANK`, `NOTHING` | Empty text; null |
| `fixed("card", "0000")` | The same for everyone |
| `EMPTIED`, for a table | No rows |

- A column of ids, numbers, dates or switches needs no naming and is kept. Every other one is named. One that isn't, one that's named and isn't there, and a stand-in that can't go in its column each stop the copy before a row is read.
- A table of a module that keeps something about people and says nothing of it, and one that no installed module owns, comes along empty, and the command says which. A table that's kept and points at one that's emptied stops the copy.
- A module that keeps nothing about people says nothing, and its tables come along.
- The kernel speaks for its own: accounts stay, with their roles and no password; sessions, links, passkeys, second factors, connected accounts, API keys, notifications, jobs, exports and the audit log don't come along. Saved keys and passwords are taken out of every settings section, a section of no installed module goes whole, and search is made again.

**What a copy is.** One row in `kernel_copy_mark`: whose it is, when it was made, and the live site's buckets, each hashed. `copies.known()` answers it and `copies.quiet()` whether nothing may leave. The kernel reads it before each request and each job, and asks the database once a minute at most.

| On a copy | |
| --- | --- |
| Mail | Dropped, whatever mailer is set. `email.sends()` is false. What's sent reads as sent |
| The live site's buckets | Read, never written: 409 `kernel.copy_only_reads`, and a deletion does nothing. A copy with buckets of its own writes to those |
| Search engines | Told to stay out, whatever `ROBOTS_NOINDEX` says |
| Every page | A label at its foot: "Test copy of {site}, made {day}. The people are made up, and no email, post or real payment leaves it.", with **Hide**, until the page is loaded again |
| `payments` | Takes a Stripe test key only |
| `social` | Posts nothing to Buffer and takes nothing back: 409 `social.test_copy` |
| `backups` | Makes none, and never touches the second store |
| `campaigns` | Leaves the bounce mailbox alone |

Jobs and requests that come before the first answer wait for it. While the database has never answered, `quiet` is true: what would leave waits for the next time.

## 3. The command

```
python -m test_copy make --into <DATABASE_URL> --owner you@example.com [--max-mb 2048]
```

Run where the live site runs, with its code and its variables. In order:

1. **What could stop it is asked first:** this is no copy itself, SITE_URL is set, the address is one, the database it goes in is empty and its Postgres no older, the live one is at most `--max-mb`, and every table is spoken for.
2. The live database is dumped as it is at one instant, straight into a new database on its own server. The emptied tables' rows aren't read.
3. Everyone in it is made up, in one transaction. The site's owner of longest standing gets the address in `--owner`.
4. That one is dumped straight into the copy's database, whole or not at all, and each table's rows are counted again.
5. The one in between is dropped, whatever happened. If anything failed after step 1, the copy's database is empty again.

The live site gets one line in its audit log, `test-copy.copy.made`, with two counts. Nothing is written to a disk. No address of a database is printed.

**It ends with what's left for a person:** a service of its own with the code to try, `python -m app.owner` there for the link to set a password with, its files, its keys, and who may see it. It says which tables came along empty for want of anybody's word, and in which columns the site's own words still hold a real person's address, and in how many rows.

## 4. What `backups` gives it

`backups` 0.1.4's `public.py`: `facts`, `dump` (with `leave_out`), `load`, `scratch`, `ready`, `counts`, `empty` and `this_site`. So the module runs no tool of Postgres's itself, and `requires` `backups`, which a site may have without setting a second store up.

## 5. Interfaces

- **No page, route, table, permission, job or setting.** A command, a hook and the kernel's label.
- `GET /api/kernel/site` gains `test_copy`, `{of, made_at}` or null. `GET /api/backups/admin/status` gains `test_copy`.
- **Migration:** `kernel_0027`, `kernel_copy_mark`.

## 6. Tests

- **Every module, on every table:** with a row in each, the plan is settled, nothing is left unsaid, and no seeded address is anywhere the command doesn't say (`tests/test_made_up.py`). A column added later and not named fails here.
- Each stand-in on real columns: the same person in two tables, null and blank left as they are, lengths, shapes and unique columns.
- A whole copy by the command, from one database to another: the content there, nobody real, the live one as it was, nothing left between.
- Each refusal, with both databases looked at after. A failure half way, and rows that don't arrive.
- On a copy: mail, each way of writing to a bucket, the headers, Stripe's live key, Buffer, the second store and the mailbox. Each with its opposite on a live site.

## 7. Not in this version

- **Making one from the admin,** or on a schedule: the whole database is behind it (decision 0127's reason).
- **Making its service on the host.** A person does, once.
- **Bringing a change back** from the copy to the live site. An update goes on by the site's own way.
- **Less than all of it:** one module's content, or the last year's.

## 8. This contract's own choices

1. People's own words are made up, not only their names.
2. Ids and dates stay the live site's.
3. Members' public pages, credits and posts stay as they are, names and all: they're published.
4. The label is on every page for everyone who can open the copy, and can be hidden until the page is loaded again.
5. Uploads are refused on a copy that uses the live site's buckets, rather than kept apart in them.
6. 2 GB unless told otherwise.
