# test-copy

A private copy of a live site to try an update on: its content is real, its people are made up, and its mail and payments are off. The contract is `dev plans/contracts/test-copy.md`; decision 0168 says why it is as it is.

## What it does

**One command, run where the live site runs,** fills an empty database with a copy of the site's:

```
python -m test_copy make --into <DATABASE_URL> --owner you@example.com
```

| In the copy | |
| --- | --- |
| Posts, pages, products, songs, prices, settings | As they are on the live site, with the same ids and dates |
| Accounts, orders, comments, messages, subscribers, licenses | As many, each where it was, by made-up people. One person is the same made-up person everywhere |
| What people wrote | Words that say nothing, as long as the real ones |
| Passwords, sessions, links in emails, passkeys, connected accounts, saved keys such as Stripe's, logs | Not there |
| You | The site's owner, with the address you gave. Nobody else can sign in |

**Nobody real leaves the live site's server.** The people are made up in a database beside the live one, which is dropped again, and only then does the copy move. Nothing in the live site changes but one line in its audit log.

**Nothing leaves the copy.** It knows what it is by a mark in its own database, so it holds even for a copy started with every one of the live site's variables:

- no email is sent;
- the live site's pictures and files are shown and never changed;
- Stripe takes a test key only, nothing is posted to Buffer, no backup is made, and the newsletter's bounce mailbox is left alone;
- search engines are told to stay out;
- each page says "Test copy" at its foot, with the day it was made.

**It stops rather than guess.** Each module says what becomes of every column that could hold somebody's words. A column nobody speaks for, such as one a site added by hand, stops the command before anything is copied, and it says which.

## Use when / avoid when

- Use when: an update, a new module or a redesign should meet the site's own content before its visitors do.
- Use when: something only goes wrong with the real site's data, and nobody should go looking in the live one.
- Use when: somebody helps with the site who shouldn't see who its people are.
- Avoid when: the site has to be brought back. That's `backups`, whose copy is the real one.
- Avoid when: the real people have to come along, as in a move to another host. Use the database's own tools.

## What it adds

- **The command** `python -m test_copy make`, with `--into`, `--owner` and `--max-mb`. It's never a button: it reads the whole database, and a stolen staff session must not be able to ask for that.
- **Audit log,** on the live site: `test-copy.copy.made`, with how many accounts and rows.
- **No** page, route, table, permission, job, event or email. Nothing about a person is kept, so there's no `privacy.py`.
- **Required:** `backups` `^0.1.4`, for Postgres's own tools. Its second store needn't be set up.

## Settings and env vars

None of its own. It reads the live site's `DATABASE_URL`, `SITE_URL` and `STORAGE_` variables.

| Option | |
| --- | --- |
| `--into` | The copy's own database, empty, by its `DATABASE_URL`. One with anything in it is refused |
| `--owner` | Your email address, to sign in to the copy with |
| `--max-mb` | The largest live database to take on, 2048 unless you say. Its server needs that much room again while the copy is made |

## Install notes

`mechframe add test-copy` brings `backups` if the site hasn't got it. Migrate and deploy. It needs the kernel at `0.1.0-dev.39`.

**To make a copy:**

1. Make an empty Postgres database, of the live one's version or a later one.
2. In the live site's own shell, run the command. It says what it's doing and ends with the next steps.
3. Make a service for the copy, with the code you want to try. Its `DATABASE_URL` is the new database, its `SITE_URL` its own address, and its `SECRET_KEY` and `ENCRYPTION_KEYS` are new.
4. There, run `python -m app.owner you@example.com`, and open the link it prints to set your password.
5. To see the live site's pictures, give it the live site's `STORAGE_` variables, with a key that only reads if your store makes one. To upload there too, give it buckets of its own instead.
6. When you're done, delete the service and its database.

**What the live site needs:** Postgres's own tools, `pg_dump` and `pg_restore`, which a site's `Dockerfile` has, in the live database's version and in the copy's, and a database user that may make a database. The command says so if either is missing.

## Extension points

- **A module of the site's own** says what becomes of its tables in its `privacy.py`'s `MADE_UP` (`kernel.made_up`, hook 21). One that keeps something about people and says nothing comes along with its tables empty, and the command names them.
- **A module that changes something outside the site** asks `kernel.copies.quiet()` first, and doesn't on a copy.
- **A page of the site's own** reads `useSite()?.test_copy`, null on a live site.

## Known limits

- **What the site publishes stays as it is,** real names too: a member's page, a credit, a post about somebody. The command says where one of its people's addresses still stands in those words, and not where a name does.
- **Ids and dates are the live site's.** Somebody who can look in both can match an account here to one there.
- **Real people are in a database beside the live one for the minutes it takes,** on the same server and behind the same password. If the server itself stops in the middle, that database stays. The next backup test or test copy drops it once it's seven hours old; its name starts with `mf_check_`.
- It copies all of the site or none of it.
- An update isn't brought from the copy to the live site. It goes on there by the site's own way.
- An upload on a copy that uses the live site's buckets is refused.

## Source and license

New code for MechFrame, written to `dev plans/contracts/test-copy.md`. The owner's code, proprietary (decision 0008). No new package.
