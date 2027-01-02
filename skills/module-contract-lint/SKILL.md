---
name: module-contract-lint
description: Check a MechFrame module (or the kernel) against the module contract before it merges or is copied into a site. Covers the manifest schema, folder layout, package and table naming, every route declaring public, member or permission access, no cross-module imports except listed public surfaces, token-only styles, data hooks and the quality gate. Use when reviewing a module PR, finishing an extraction, or when a site's mechframe check fails.
---

# Module contract lint

A module is only reusable if it keeps the contract (SPEC.md sections 4 to 16). This is the checklist and the commands that prove each point. Run it from the MechFrame repo root, or from a site whose modules were copied in. Where the spec has changed since this skill was written, the spec wins.

Report every row as pass or fail with the command or file that shows it. A row that can't be checked yet (the CLI isn't built, the module has no web binding) is "not applicable", with the reason. Never mark a row passed by reasoning about code you haven't run.

## 1. The manifest

- `python -m tools.validate_schemas` passes. It checks every `module.json` against `schema/module.schema.json`, plus:
  - the folder is named by the id;
  - the backend package is the id with `-` turned into `_`;
  - every table starts with `<id_>_`;
  - every permission and notification key starts with `<id>.`.
- `use_when` holds 2 to 4 concrete sentences an agent can match against a brief. `avoid_when` names the better choice.
- `requires.modules` lists every module whose `public.py` or `web/public.ts` this module imports, and nothing else.
- `data_hooks.export` and `delete` are true when any table references `auth_user`.
- `source` names the project, the commit and the license.

## 2. Folder layout

```
modules/<id>/module.json MODULE.md CHANGELOG.md
  backend/<id_>/ models.py schemas.py service.py router.py [events.py jobs.py server_copy.py public.py emails.py revisions.py proof.py rehearsals.py page_errors.py]
  migrations/     its own Alembic branch
  web/            module.web.ts api.ts public.ts pages/ components/
  tests/          backend/ web/ e2e/ contract/
```

The kernel finds a module by fixed names (decision 0009): `router.py`'s `router`, `schemas.py`'s `Settings` (every field defaulted; secrets typed `SecretStr`), and `__init__.py`'s `CSP` list of (directive, https origin).

## 3. Routes declare their access

Every route under `/api/` must carry `Depends(public)`, `current_user`, `optional_user` or `require_permission(...)`. The kernel's audit finds the ones that don't:

```python
from kernel.access import undeclared
assert undeclared(app) == []          # also served by the harness at GET /api/_test/routes
```

FastAPI 0.16x keeps included routers whole in `app.routes`, so walk them with `fastapi.routing.iter_route_contexts(app.routes)`. Each context has `.path`, `.methods` and `.dependant` with the router-level dependencies applied. A loop over `app.routes` alone misses every module route.

Also check:
- nothing changes state on GET;
- admin routes live under `/api/<id>/admin`;
- errors are `Problem("<id>.<snake_case>", status, detail)`, never a bare `HTTPException` with a string;
- lists are cursor-paginated (`?cursor=&limit=`, at most 100, `{items, next_cursor}`).

## 4. Boundaries

- No import of another module's package except `<other>.public`, and only when `<other>` is in `requires.modules`. List the other modules' package names, then:
  `grep -rnE "^\s*(from|import) (blog|shop|comments)\b" modules/<id>/backend` (your names in the group). Every hit must be `<other>.public`.
- Imports from the kernel come only from `kernel` (its `__init__`), never `kernel.<private module>`.
- No foreign key into another module's tables (read the migrations).
- The web binding imports only `@/kernel` and other modules' `public.ts`, as `@/modules/<other>/public` with `<other>` in `requires.modules` (decision 0057); no business logic in it. `grep -rn "@/modules/" modules/<id>/web` lists them, each `@/modules/<other>/public`, and no relative import climbs out of `web/`.

## 5. Data and security

- Bodies are Pydantic in strict mode; no `dict` parameters.
- Secrets live in `Settings` as `SecretStr` (sealed by the kernel) or in env vars, never in the repo or the logs.
- Outbound HTTP has a timeout, and any URL a user supplied goes through the SSRF guard.
- Third-party hosts enter the CSP only through the module's `CSP` list.
- Personal data: `export_user_data` and `delete_user_data` exist, are tested, and handle `auth.user.deleted`.
- Records that grow declare a retention period.

## 6. Front end

- Colours, spacing and radii come only from theme tokens: `grep -rnE "#[0-9a-fA-F]{3,8}\b|rgb\(|hsl\(" modules/<id>/web` finds nothing.
- `defineModule` admin routes start with `/admin/` and name a permission: one key, or `{ anyOf: [...] }` of two or more different keys for a page whose sections each need their own, which then draws each section, and each control, only for the holders of the permission its routes ask (decision 0097).
- Every page has a component test.

## 7. The quality gate (SPEC.md section 16)

```
python -m ruff check modules/<id> && python -m black --check modules/<id>
python -m mypy   # strict, and pyproject's files include modules/*/backend (decision 0015)
python -m pytest modules/<id> --cov=modules/<id>/backend --cov-fail-under=85
npm run lint && npm run typecheck && npm test
```

Then the migration round trip, the contract tests (HTTP only, no imports of the module's Python), Playwright smoke and axe for each route, the server-copy test for public pages, and gitleaks and pip-audit clean. For any code lifted from VybeSite, the brand check must pass too.

## 8. Contract hooks (SPEC 7, "Hooks every module can fill"; decision 0052)

A hook is optional: check only the ones the module takes part in, and that it doesn't solve a hook's problem its own way instead.

- **Content lifecycle:** every type in module.json's `content_types` with `lifecycle: true` has a model in `lifecycle.py`'s `PUBLISHABLE` subclassing `lifecycle.Publishable`, with `__content_type__` set to that key, and no other model is listed. The migration writes `*lifecycle.columns()` and `*lifecycle.table_args("<table>")`. Public reads, the server copy and the sitemap filter with `lifecycle.visible(Model)`; only `lifecycle.publish`, `schedule` and `unpublish` change `status`, `publish_at` and `published_at`. No status column, publish date or publishing job of the module's own.
- **Taxonomy:** every vocabulary a content type's `taxonomy` names is in the same manifest's `vocabularies`, and a shared key agrees with the other modules' `hierarchical`. The module tags only through `taxonomy.tag`, reads with `terms_for` and `tagged`, and calls `taxonomy.untag_all` in the transaction that deletes a tagged thing. No term, tag or category table of its own (SPEC 10), and no term carrying what the content keeps private.
- **Search index:** every type in module.json's `content_types` with `search: true` has a `search.Source` in `search.py`'s `SEARCH` naming that `content_type`, and no other. Its `document` answers None for what isn't public and its `documents` yields public things only, each with a plain-text body and a path on the site. Content without lifecycle calls `search.index` and `search.remove` in the transactions that show, change, hide or delete it; content with lifecycle calls `search.index` where a published thing is edited. No search table or index of its own (SPEC 10).
- **Bot check:** every public form (a route under `public` that takes a person's words or address) has `bot: kernel.BotProof | None` in its body, calls `await bot.verify(request, body.bot, form="<id>.<form>", db=db)`, with the route's own session, before it stores anything, keeps a `Held` submission set apart with its reason (never dropped, never mailed on), and answers the sender the same either way; its page draws the kit's `<BotFields />` and sends `useBotProof().proof()`. Only a bot-check module gives `__init__.py`'s `BOT_PROVIDER`.
- **Consent categories:** each `CSP` entry for a host that tracks, advertises or plays someone else's media names its category as a third item (`analytics`, `marketing` or `media`), and only a host the site can't work without (a payment provider's script) is left `necessary`. Whatever the web binding loads from a categorised host (a script tag, an iframe, a pixel) sits inside `<ConsentGate category>`, an embed's facade calling its `grant`; nothing loads it before. The module keeps no consent record of its own, on the server or in another cookie.
- **Export and erase:** a module whose tables reference a user, or that keeps a person's address, has `data_hooks` `{"export": true, "delete": true}` and `privacy.py`'s `async def export_user_data(db, subject)` and `delete_user_data(db, subject)`; one that holds nothing about anyone has neither. The export finds by `subject.user_id` and by `subject.email` (case-insensitively) everything the module holds about the person, and answers lists of JSON objects by name, with no secret, token or hash in them; the deletion removes or anonymises the same rows in the caller's transaction and never commits.
- **Dashboard cards:** what an admin must set up before the module works is in `dashboard.py`'s `SETUP`, each `setup.Step` with a page that does it, the permission it takes and a cheap `async done(db)` that reads, never writes; what needs someone's attention is an `attention.Item` from `ATTENTION`, keyed `<id>.<name>`, naming its permission and saying what's wrong, why it matters and the page that fixes it. No setup checklist or warning banner of the module's own on its admin pages.
- **Entitlements:** a module that opens a thing for a person (a purchase, a membership, a grant) lists the kinds in module.json's `grants` and gives `entitlements.py`'s `GRANTS`, an `entitlements.Source` for each, the kind `<module id>.<name>` of the thing locked (possibly another module's), at most 80 characters, none twice: the start refuses a source the manifest doesn't list and a listed kind with no source. `grant(db, subject, resource_id)` is a check that spends nothing and answers an `entitlements.Grant` or None, reading `subject.user_id`, and `subject.email` only as the kernel gives it (confirmed); `offers` answers words and a path on the site. A module that locks a thing puts `Depends(require_access(kind, param=, permission=))` on its route, or asks `entitlements.check` and `granted` in code, and never reads the granting module's tables or imports it; where it counts uses ("3 left") it spends in its own transaction and checks again there. The records (purchases, subscriptions) live in the granting module's own tables: no kernel table, no permission, no role for them. Flag an `if user.purchased` check of another module's table where a kind would do.
- **Item references:** every source in `refs.py`'s `REFS` is a `refs.Source` whose `type` is `<id>.<name>` and whose `label` is set, one source a type. `find` answers drafts too, each `Ref` saying `live`, and leaves out an id that's gone; a `Ref` MAY carry `caution` and `changed` (a time with its zone), and a module that offers the thing shows its `caution` with it (decision 0125); `pick` answers a page of at most `limit` (1 to 50) from its `cursor`, drafts too, newest edit first, matching `q`, with the next page's `next_cursor`. A module that points at another's things stores `{type, id}` with no foreign key, reads them only through `kernel.refs`, treats `UnknownType` as nothing to show, and doesn't require the module it points at for this. A module that points MAY give `USES` in `refs.py`, each a `refs.Pointer` whose `uses` answers a list of `refs.Use` for each id it places, any state counted; a module whose things are placed reads `kernel.refs.uses` for "Used in" and refuses a delete while there's any (decision 0081). A module that gives `USES` checks each thing it newly stores with `kernel.refs.find(..., pin=True)` in the transaction that stores it, and a delete it guards locks its own row, then reads `kernel.refs.uses(..., deleting=True)`, so neither races the other (decision 0092). A `refs.upload` entry in the web names the module's own `<id>.<name>` type, the permission its upload needs and its words, and its `upload` sends the file to the module's own routes; only a module that points draws them. A module with a public page for a person MAY give `PAGES` in `refs.py`, each a `refs.Pages` whose `pages` answers, by account id, only accounts whose page the site shows now (`live`, with a `path`); a module that shows names reads them only through `kernel.refs.pages`, links a page only beside the name it already shows for that account, and treats none as no link (decision 0090).
- **Site options:** a module that takes what the site's code gives it has `__init__.py`'s `SITE_OPTIONS`, a type (a frozen dataclass or the like) that checks its own value as it's made, named with an example in its `MODULE.md`; it reads the value only through `kernel.site_options(id)` and works as it would with no site code when that answers None. Nothing the owner changes on the admin is an option (that's `Settings`), and no module reads the site's `app/site/options.py` itself (decision 0082).
- **Seed data:** `seed.py`'s `seed`, if there is one, is `async def seed(db, ctx: seed.Context) -> None` and idempotent: fixed ids or slugs and a check or an upsert before each write, so a second run changes nothing; its times come from `ctx.now`, its draws from `ctx.random`, its people from `ctx.user(role)` (never `owner`) and its images from `ctx.put_image`. It never commits (the run does), reads no live data from outside, and nothing but `kernel.seed.run` calls it.
- **Recovery:** ask what the module would do on a database put back from last week's copy: send something scheduled a second time, charge, post, or act on a clock that ran out since. If the answer isn't "nothing", it has `recovery.py`'s `async def settle(db, copied_at) -> Sequence[str] | None`, which makes that safe in the caller's transaction, never commits and never sends, and MAY answer plain sentences for whoever is restoring, with no name or address in them. A send it stops stays stopped until a person says so. A module that does nothing on its own has no `recovery.py`: the kernel already holds every queued job, ends every session and link, and erases again the accounts deleted since (decision 0126).
- **Mail watch:** each email the module sends has a name staff know, its template's `label`, and one whose code or link runs out gives `lasts`, equal to what the route allows. Every `email.queue_message` gives `kind="<id>.<name>"`; without it the email counts as `other`. Look for a send the module leaves out in silence (an `if` that returns before `email.queue`): it calls `email.skipped` with a key of `emails.py`'s `EMAIL_SKIPS`, while the public's answer stays the same for everyone. A module that reads a bounce mailbox or a provider's signed webhook reports each message it finds with `email.outcome`. Only a module that keeps what became of the site's emails has a `mail.py`, and its `WATCH` stores no subject, word, link or provider's text (decision 0128). An email a person can stop has a way out that works while the module is off: its route and its one-click address marked `kernel.opt_out`, its page in module.json's `routes.while_off` and `whileOff` on the web route, both added to `tests/test_ways_out.py` (a file of MechFrame's own repo: for a module copied into a site, check it there, or leave this part out and say why); and `EMAIL_CHECKS` in `emails.py` for its kind, so one still queued isn't sent after they've left (decision 0159).
- **Versions and trash:** each type of thing staff write and delete has `revisions: true` in module.json's `content_types` and a `revisions.Source` in `revisions.py`'s `REVISIONS`, and neither without the other. Every service function that saves it locks its row, then calls `revisions.before`, changes it, and calls `revisions.keep`; every one that deletes it locks it, checks what may refuse the delete (`refs.uses(..., deleting=True)`), then calls `revisions.trash` before any row goes. Look for a second way to save or delete the thing (an import, a job, a bulk action) that skips them. `fields` puts no sign-off, published state, stock count, outside price, secret or address in `values`, and what `make_again` needs of those in `aside`; every key of `values` has a label. `put_back` goes through the module's own save, its checks and its 409; `make_again` makes a draft under the old id at a free address, and neither sends, charges or tells anyone again. What a delete can't take back (`media.release`, files deleted from the bucket, what a listener to its deleted event cleans up for good) is in `let_go`, which works with the module off. A thing that's a person's own sets `Fields.owner`, and a field that holds an account's id is in the source's `people`. A clean-up that looks for things that are gone asks `revisions.trashed` first. The editor draws `<History>`, its delete dialog says Trash and 30 days, and the delete ends in `useTrashNote()`'s note (decision 0134). A type with none of this says in its dialog that the delete is final.
- **Proof of a sale:** a module that sells through payments, or delivers or records something about a sale, has `proof.py`'s `PROOF`, `async def (db, purpose) -> proof.Proof | None`. It answers None for a purpose that isn't its own or that it doesn't know, and says only what the module recorded and when: no guess, no advice, and no count or time it doesn't keep. What the site hasn't done yet goes in `gaps`, never among the facts. After an erase it names nobody. A module that sells also hears `payments.dispute.changed` and asks `payments.public.held` how the payment stands now, rather than trusting the event's own word: what was bought is closed while it's held and opens again after, with nothing revoked (decision 0153).
- **Where an old address went:** a module with `server_copy.py`'s `MOVED` gives a `server_copy.Finder` whose `find(db, path, by)` answers None for what it doesn't know. It writes only with a `by`, never commits, and keeps nothing about who asked. A move of its own points to `SITE_URL`'s paths or to an `https` address with `away=True`, and never back to where it came from, through others too. A path it builds from what a visitor typed can't become another host (`//evil.example`) (decision 0154).
- **Staff's tools on the site's pages:** an entry in `site.tools` names its `permission`, and every route its part reads asks for the same one. It's an overlay: it takes no room on the page, marks what it draws so it never picks or counts itself, sits under the kit's notes (`z-index` below 1000), leaves the page's own keys alone while it's shut, and draws nothing when its read answers 403 (decision 0160).
- **A file it makes:** a module with `routes.files` in module.json has `server_copy.py`'s `MADE_FILES`, a `server_copy.Files`, and neither without the other. `file` answers for anyone, so it holds only what the public may see, read as its pages read it (`lifecycle.visible`), and is the same, byte for byte, until something in it changes, or no reader ever gets a 304. It answers None for what isn't there and lets a database error through. `alternates` is asked for every public page, so it reads next to nothing. A page that only carries a thing's words says so with `Page.text`, so a feed has them whole (decision 0161).
- **A rehearsal:** a module with a public form, a sign-up or something to buy has `rehearsals.py`'s `REHEARSALS`, a tuple of `rehearsal.Rehearsal`, and each `run` calls the service its real route calls, never a copy of it. It raises `rehearsal.NotNow` when there's nothing to try and lets everything else through. Its tests try it against a real database and count every table it could touch before and after, and show that what a rollback can't undo was avoided or undone: an email sent at once, a file stored, a thing made at another company, a sequence's number (decision 0165).
- **An error in a visitor's browser:** only a module that does something with each has `page_errors.py`'s `HEAR`, `async def (db, error: page_errors.PageError)`. It keeps a count, never a row each time, and treats `message` as anybody's words, since anybody can send one. No module sets `window.onerror` or sends errors itself: a part that may fail to draw is inside the kit's `ErrorBoundary` with its `where`, and the kernel does the rest (decision 0166).
- **People in a test copy:** a module with `data_hooks` gives `privacy.py`'s `MADE_UP` (`kernel.made_up`): each of its tables, and in each every column that could hold words, the kept ones by `made_up.kept(...)`. A person's address is `EMAIL` in every table it's in, never `WORDS`, so one person stays one; their own words are `WORDS`; a hash or key that opens something is `CODE` or `NOTHING`; a sealed token is `BLANK` or `NOTHING`; a log or a queue is `EMPTIED`. Nothing that's kept can hold what a person typed. Anything the module changes outside the site's database and buckets asks `copies.quiet()` first, with a test that it isn't done on a copy (`copies.pretend`) (decision 0168).

## Report

```markdown
## Contract lint: <id> <version>
| Area | Result | Evidence |
| --- | --- | --- |
| Manifest | pass | validate_schemas: 0 problems |
| Routes declare access | fail | POST /api/<id>/import has none |
...
**Blocking:** <rows that fail>  **Follow-ups:** <non-blocking notes>
```
