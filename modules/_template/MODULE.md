# my-module

<!-- Every section is required (SPEC.md section 17). Delete the comments as you fill them. -->

## What it does

<!-- Two or three sentences a site owner would understand. -->

## Use when / avoid when

<!-- Same sentences as module.json, with a line of explanation each. -->

## What it adds

| Kind | Items |
| --- | --- |
| Routes | |
| Tables | |
| Slots | |
| Permissions | |
| Events | emits: ; listens: |
| Notifications | |

## Settings and env vars

## Install notes

<!-- Anything beyond `mechframe add my-module`: provider accounts, DNS, keys the owner must enter. -->

## Extension points

<!-- Settings, slots, events and public.py / web/public.ts exports a site can use instead of editing the copy. -->

<!-- The contract hooks it fills (SPEC 7's index): content lifecycle (its `content_types` with `lifecycle: true`, lifecycle.py's PUBLISHABLE), taxonomy (its `vocabularies` and `content_types[].taxonomy`, tagged through `kernel.taxonomy`), search index (its `content_types` with `search: true`, search.py's SEARCH), seed data (seed.py's `seed`, idempotent), bot check (each public form's `bot: kernel.BotProof`, judged by `bot.verify`, a held submission kept apart), consent categories (each `CSP` entry's third item, what it loads held in `<ConsentGate>`), export and erase (`data_hooks` and privacy.py's `export_user_data` and `delete_user_data`), dashboard cards (dashboard.py's `SETUP` steps and `ATTENTION` items, each naming its permission), item references (refs.py's REFS, what another module may point at, read through `kernel.refs`; its USES, where it places other modules' things; the web's `refs.upload`, an offer to make its type from a file; its PAGES, the page it shows for an account, read through `kernel.refs.pages`), site options (`__init__.py`'s `SITE_OPTIONS`, the type of what the site's code gives it in `app/site/options.py`, read through `kernel.site_options`: name the type and show an example here), entitlements (`grants` and entitlements.py's GRANTS, a source for each kind of thing it opens for a person, such as a paid file; another module's route locks it with `kernel.require_access(kind)`), recovery (recovery.py's `settle(db, copied_at)`: what it makes safe on a database put back from a copy, such as a send still scheduled; delete the file when the module does nothing on its own), mail watch (each email's `label`, and `lasts` where its link runs out; `kind=` on `email.queue_message`; `EMAIL_SKIPS` and `email.skipped` where it sends nothing on purpose; for an email a person can stop, `kernel.opt_out` on the route that stops it, its page in `routes.while_off`, and `EMAIL_CHECKS`; `mail.py`'s WATCH, for a module that keeps what became of the site's emails), versions and trash (`content_types[].revisions: true` and revisions.py's REVISIONS, a source for each type of thing staff write and delete; its service's `revisions.before`, `keep` and `trash`; `<History>` and `useTrashNote()` in its editor), proof of a sale (proof.py's PROOF: what it recorded of a sale, and when, for whoever answers a buyer's bank; a module that sells also closes what was bought while `payments.public.held` says so), old addresses (server_copy.py's MOVED, a `server_copy.Finder`: where an address the site doesn't have went, asked last), a file it makes (`routes.files` and server_copy.py's MADE_FILES, a `server_copy.Files`, such as a feed), a rehearsal (rehearsals.py's REHEARSALS: each thing a visitor does here that can stop working while its page still opens, tried with nothing kept), errors in visitors' browsers (page_errors.py's HEAR, for a module that does something with each), people in a test copy (privacy.py's MADE_UP, what becomes of each column that could hold somebody's words), and the rest as they land. -->

## Known limits

## Source and license

<!-- Where it was lifted from (project, commit, paths) and its license. -->
