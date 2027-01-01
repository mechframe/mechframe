# MechFrame Spec v1.31

Version 1.31 · 2027-01-01 (decision 0164); 1.30 on 2026-12-31 (decision 0161); 1.29 the same day (decision 0160); 1.28 the same day (decision 0154); 1.27 the same day (decision 0153); 1.26 the same day (decision 0158); 1.25 the same day (decision 0157); 1.24 the same day (decision 0156); 1.23 the same day (decision 0155); 1.22 the same day (decision 0159); 1.15 on 2026-12-30 (decision 0150); 1.14 the same day (decision 0149); 1.13 the same day (decision 0148); 1.12 the same day (decision 0147); 1.11 the same day (decision 0146); 1.10 the same day (decision 0132, amended); 1.9 the same day (decision 0145); 1.8 the same day (decision 0134); 1.7 the same day (decision 0133); 1.6 the same day (decision 0128); 1.5 the same day (decisions 0131 and 0132); 1.4 the same day (decision 0130); 1.3 the same day (decision 0129); 1.2 on 2026-12-29 (decision 0126); 1.1 the same day (decision 0125); frozen as v1.0, 2026-12-27 (decision 0091); first written as v0.1, 2026-11-12. From phase K0 on, this file is the source of truth, and since 2026-11-13 the only copy: the claude.ai doc "AI DevKit Spec v0.1" is retired, frozen as of 2026-11-12 (decision 0017). Every change here gets a decision record in `docs/decisions/`, a line in the change log at the bottom, and a note to the owner listing the sections that changed.

## 1. Purpose and scope

MechFrame is a library of modules that any AI agent copies into a site's repo and wires together from a short brief. It exists to cut build time on the owner's own and client sites. It is not a hosted platform.

**In scope for v1:** websites, meaning a public site, a member area and an admin, built from one kernel plus modules.

**Later:** desktop (Avalonia) and mobile front ends over the same module APIs (section 18).

**Non-goals for v1**

- Not a WordPress-style CMS. Nothing is installed at runtime; modules are copied in at build time.
- Not a hosted backend. Baseframe stays a separate product.
- No marketplace and no third-party module authors.
- No code loaded from the database or from the network at runtime.

The words MUST, SHOULD and MAY are used as in RFC 2119.

## 2. Locked decisions and the v1 stack

The backend is Python, modules are copied in, and auth is homemade. These were locked on 2026-11-12. The inventory behind them is the project doc `mechframe-inventory-and-stack-plan.md`.

| # | Decision | Why |
| --- | --- | --- |
| D1 | Backend in Python with FastAPI | About 19 existing backends, and VybeSite's hardened kernel, lift instead of being rewritten |
| D2 | Modules are copied into each site's repo, never installed as packages | This is a build tool for the owner and AI agents, not a CMS. Copied code can be customized freely |
| D3 | Homemade auth, owned by the kernel | No vendor lock-in, and full control of security behavior (section 14) |
| D4 | A TypeScript port is studied after v1.0 | v1 keeps every contract language-neutral so a port stays cheap (section 19) |

| Layer | v1 choice |
| --- | --- |
| Server language | Python 3.12+, typed (mypy strict on the kernel) |
| Web framework | FastAPI, Pydantic v2, pydantic-settings |
| Database | PostgreSQL 16+ via async SQLAlchemy 2 and asyncpg |
| Migrations | Alembic, one branch per module |
| Front end | React 19, Vite, TypeScript (strict) |
| Routing and data | React Router 7 (library mode), TanStack Query |
| Styling | Design tokens as CSS custom properties; Tailwind v4 mapped to the tokens |
| API types | Types from openapi-typescript and a client from openapi-fetch, both generated from FastAPI's OpenAPI schema |
| Realtime | FastAPI WebSockets, fanned out between processes by Postgres `LISTEN`/`NOTIFY`, so no broker: in community's `live.py` for now, in the kernel once a second module needs it (decision 0085) |
| Background jobs | Kernel worker and scheduler on a Postgres-backed queue, so no broker; the worker runs in the web process unless a site runs it as a service of its own (decision 0035) |
| File storage | S3-compatible (Cloudflare R2) via boto3 |
| Email | SMTP first; Resend's HTTPS API only where the host blocks SMTP (decision 0033) |
| Payments | Stripe |
| Deploy | Docker on Railway |
| Dependencies | uv-compiled, hash-pinned, with pip-audit floors (the VybeSite pattern) |
| Tests | pytest; Vitest with React Testing Library; Playwright |

## 3. Vocabulary

| Term | Meaning |
| --- | --- |
| Site | One project's repo, built from MechFrame |
| Kernel | The always-installed core that every module depends on: auth, users, roles, settings, database, email, notifications, storage, events, jobs, moderation, security, module switches |
| Module | A folder copied into a site: a capability, one or more bindings and a manifest |
| Capability | A module's platform-neutral part: data, services, HTTP API, events |
| Binding | A module's UI for one platform. `web` in v1; `avalonia` and `mobile` later |
| Manifest | A module's `module.json`, which agents read to pick and install it |
| Recipe | A preset list of modules and settings for one kind of site |
| Theme | A token set: color, type, spacing, radius, motion |
| Slot | A named place in the kernel UI that a module can add to |
| Lock file | A site's `mechframe.lock.json`: which kernel and module versions were copied, with file hashes |

## 4. Repository layout

MechFrame is one repo of sources; a site is a separate repo that holds copies. Every module has the same fixed folders, so an agent always knows where things go.

**The MechFrame repo**

```
mechframe/
  AGENT-GUIDE.md          start here, for any AI
  AGENTS.md  CLAUDE.md    repo rules for agents (same content)
  SPEC.md                 this spec, versioned
  ADVISORIES.md           security advisories (section 13)
  updates.json            what each change touches in a site (section 13)
  catalog.json            generated from every module.json
  schema/                 JSON Schemas: module, recipe, lock file, events
  kernel/
    kernel.json
    backend/kernel/       auth, users, roles, settings, db, email, storage,
                          events, jobs, security, modules, crypto, audit,
                          notifications, moderation
    migrations/           Alembic branch "kernel"
    openapi.json          generated and committed: the /api/auth and /api/kernel paths
    web/                  app shell, session hooks, API client, slots, UI kit
    tests/
  modules/<id>/
    module.json
    MODULE.md
    CHANGELOG.md
    backend/<id_>/        __init__.py models.py schemas.py service.py router.py   (<id_> = id with _ for -)
                          events.py jobs.py server_copy.py public.py emails.py moderation.py recovery.py mail.py
                          revisions.py proof.py
    migrations/           Alembic branch "<id>"
    openapi.json          generated and committed
    web/                  module.web.ts api.ts public.ts pages/ components/   (routes are defined in module.web.ts)
    tests/                backend/ web/ e2e/ contract/
  themes/<name>/          tokens.json tokens.css
  recipes/<name>.json
  templates/site/         the empty site every project starts from
  cli/                    mechframe new | add | remove | twin | check | upgrade | catalog | create-owner | seed | mcp
  docs/decisions/
```

**A site built from it**

```
<site>/
  mechframe.lock.json
  CLAUDE.md  AGENTS.md  README.md  .env.example  compose.yaml
  requirements.txt  requirements-dev.txt  pyproject.toml
  backend/
    app/main.py           builds the app from the kernel and the modules in app/modules.py
    app/modules.py        MODULE_IDS, written by mechframe add and remove
    app/migrations.py  app/worker.py  app/owner.py  app/seed.py
    app/__init__.py       puts backend/modules on the path; installed(MODULE_IDS) builds each with load_module
    app/site/             this site's own backend code: pages.py, its pages' server copy (SITE_PAGES); seed.py, its own seed data; options.py, what its code gives its modules (OPTIONS)
    alembic/              env.py loads every branch
    kernel/               copied: kernel/backend/kernel/ and kernel.json
    migrations/kernel/    copied: kernel/migrations/
    migrations/<id>/      copied: modules/<id>/migrations/
    modules/<id_>/        copied: modules/<id>/backend/<id_>/, module.json, MODULE.md, CHANGELOG.md
    tests/                conftest.py (a throwaway Postgres), test_app.py, test_migrations.py, test_pages.py, e2e_server.py
  web/
    src/kernel/           copied: kernel/web/
    src/modules/<id>/     copied: modules/<id>/web/
    src/modules.ts        written by mechframe add and remove
    src/site/             this site's own pages and overrides: site.ts lists them (defineSite)
    src/theme/tokens.css  copied: themes/<theme>/tokens.css; twin.css beside it, on a site that offers light and dark (section 8)
  Dockerfile  .dockerignore  .github/workflows/{ci,update}.yml
  .railway/railway.ts   the site on Railway as code; package.json pins Railway's SDK for it
```

A copy leaves tests, caches and the web folders' own package files behind: MechFrame's CI tests what it copies, and the lock's hashes prove a copy is what was tested (decision 0047). Code written for one site goes in `site/` folders. Copied folders MAY be edited, but `mechframe check` reports every edit against the lock file (section 12).

A site's Python runs with `backend` on the path: `PYTHONPATH=backend` in a terminal, `/app/backend` in the image, `pythonpath` in `pyproject.toml` for the tests. `mechframe new` copies `templates/site/` and this checkout's pinned requirements, writes the site's name and theme in, and adds the kernel and the lock. The Dockerfile's command is the start command on any host. On Railway, `.railway/railway.ts` declares the web service built from it, with its pre-deploy migrations, health check and every setting, and a Postgres; the site's owner applies it with `railway config apply`, since a new service reads no `railway.toml` (decision 0048).

MechFrame itself lives at `C:\DEV\AI-DevKit`, in the GitHub repo `mechframe/mechframe` (decision 0034): public for now, the code still proprietary (decision 0011).

## 5. Module manifest (module.json)

Every module MUST ship a `module.json` that validates against `mechframe/schema/module.schema.json`. Agents pick modules from `use_when` and `avoid_when`; the CLI installs from the rest.

| Field | Type | Rule |
| --- | --- | --- |
| `id` | string | Lowercase letters, digits and hyphens. Used as written for the route prefix and the Alembic branch; with hyphens turned into underscores for the table prefix and the Python package (`print-on-demand` becomes `print_on_demand`) |
| `name`, `summary` | string | `summary` is one line, 120 characters at most |
| `version` | semver | Section 13 |
| `status` | enum | `experimental`, `stable` or `deprecated` |
| `category` | enum | `content`, `community`, `comms`, `commerce`, `admin`, `media`, `security`, `ai` |
| `use_when`, `avoid_when` | string[] | Plain sentences an agent matches against the brief |
| `requires` | object | `kernel` range, plus `modules` as `{id: range}` |
| `conflicts` | string[] | Module ids that cannot be installed alongside |
| `permissions` | object[] | `{key, description, default_roles}`. Keys are `<id>.<resource>.<action>` |
| `settings` | object[] | `{key, type, default, secret, description}`: the summary an agent reads. The `Settings` model in `schemas.py` is the source of truth (section 7); `mechframe check` fails a manifest that disagrees with it, and `secret` is true exactly for its `SecretStr` fields |
| `env` | object[] | `{name, required, description}` |
| `routes` | object | `api` prefix, plus `public`, `member` and `admin` paths |
| `tables` | string[] | Every table the module owns |
| `events` | object | `emits` and `listens`, by event name |
| `slots` | string[] | Kernel UI slots it fills (section 8) |
| `bindings` | string[] | `["web"]` in v1 |
| `jobs` | object[] | `{name, schedule}` for scheduled work |
| `notifications` | object[] | `{key, description, default}` for each kind of notice the module sends; default is in_site, email or both. The kernel builds each person's notification preferences from these |
| `content_types` | object[] | Optional. `{key, label, lifecycle, taxonomy, search, revisions}` for each kind of content the module holds, the key `<id>.<entity>`: what the contract hooks that work on content read (decision 0052). `lifecycle: true` makes it publishable through `kernel.lifecycle` (7, 10); `taxonomy` lists the vocabularies it's tagged from, each one this manifest's `vocabularies` declares; `search: true` lets site search find it, from a source in the module's `search.py` (`kernel.search`, 7, 10); `revisions: true` says its versions are kept and a delete waits in the trash, through a source in the module's `revisions.py` (`kernel.revisions`, 7, 10; decision 0134) |
| `vocabularies` | object[] | Optional. `{key, label, hierarchical}` for each list of terms the module's content is tagged from (`kernel.taxonomy`, decision 0052). The key is lowercase and shared: modules naming the same key share one vocabulary, and the start refuses two that disagree on `hierarchical`. `hierarchical: true` lets a term sit under another |
| `data_hooks` | object | `export` and `delete` set to true when the module holds personal data, and only then: `privacy.py` gives `export_user_data` and `delete_user_data` to match, and the start refuses a manifest and a file that disagree (decision 0052). Required if any table references a user |
| `grants` | string[] | Optional. The kinds of thing the module can open for a person, each `<module id>.<name>` of the thing locked, which may be another module's (`memberships` opens `media.video`): what the entitlements hook reads (decision 0052, hook 9). Its `entitlements.py`'s `GRANTS` gives a source for each, and the start refuses a source whose kind the manifest doesn't list and a listed kind with no source; the schema's checker refuses a kind listed twice |
| `source` | object | Where the code was lifted from, the commit, and the license |

```json
{
  "id": "blog",
  "name": "Blog",
  "version": "0.1.0",
  "status": "experimental",
  "category": "content",
  "summary": "Posts with a rich editor, topics, related posts and optional AI drafting.",
  "use_when": ["The site publishes articles, news or updates", "The brief mentions SEO or content marketing"],
  "avoid_when": ["The site has a single static page", "Posts are really products; use shop instead"],
  "requires": {"kernel": "^0.1", "modules": {"media": "^0.1"}},
  "conflicts": [],
  "permissions": [
    {"key": "blog.post.write", "description": "Create and edit drafts", "default_roles": ["editor", "admin"]},
    {"key": "blog.post.publish", "description": "Publish and unpublish", "default_roles": ["admin"]}
  ],
  "settings": [{"key": "posts_per_page", "type": "int", "default": 10, "secret": false, "description": "Posts on each list page"}],
  "env": [],
  "routes": {"api": "/api/blog", "public": ["/blog", "/blog/:slug"], "member": [], "admin": ["/admin/blog"]},
  "tables": ["blog_post"],
  "events": {"emits": ["blog.post.published"], "listens": ["auth.user.deleted"]},
  "slots": ["nav.public", "nav.admin", "admin.dashboard.widget"],
  "bindings": ["web"],
  "jobs": [{"name": "send_digest", "schedule": "0 8 * * 1"}],
  "notifications": [{"key": "blog.comment_reply", "description": "Someone replied under your post", "default": "both"}],
  "vocabularies": [{"key": "topics", "label": "Topics", "hierarchical": false}],
  "content_types": [{"key": "blog.post", "label": "Post", "lifecycle": true, "taxonomy": ["topics"], "search": true}],
  "data_hooks": {"export": true, "delete": true},
  "source": {"from": "VybeSite", "commit": "TBD", "license": "proprietary"}
}
```

`routes` MAY also list `while_off`: those of its `public` pages that open while the module is off, each a fixed address with no `:name`. Only a person's way out of the site's emails goes there (section 7, decision 0159).

`routes` MAY list `files`: the addresses of files the module makes, such as a feed at `/feed` (section 9, decision 0161), as `public`'s are written but for the first segment, which is always fixed. They're checked with every module's pages, so no two answer one address, and its `server_copy.py`'s `MADE_FILES` answers them: neither goes without the other.

## 6. Kernel API contract

Modules MUST import only from the kernel's public surface: `kernel/__init__.py` on the backend and `kernel/web/index.ts` on the front end. Anything else in the kernel is private and may change in any release. The public surface follows semver.

**Backend (Python).** For modules. "Since" is the kernel phase that adds the name: a name is in `kernel/__init__.py` once it's built: of K3, storage, email, jobs, events, audit, notifications, moderation and server_copy are so far.

| Name | Gives | Example | Since |
| --- | --- | --- | --- |
| `get_db` | An async SQLAlchemy session, one per request | `db: AsyncSession = Depends(get_db)` | K1 |
| `Base` | The declarative base every module's models subclass, with the kernel's naming convention | `class Post(Base): ...` | K1 |
| `public` | The access mark for a route anyone may call (section 7: every route declares its access) | `dependencies=[Depends(public)]` | K1 |
| `opt_out` | The access mark, in place of `public`, for a person's own way out of the site's emails: anyone may call it, and it answers while its module is off or left out of `MODULES` (section 7, decision 0159) | `dependencies=[Depends(opt_out)]` on `POST /unsubscribe` | Hooks |
| `require_module(id)` | 404 while the module is switched off (VybeSite's `require_part`), but for its `opt_out` routes | Added by the kernel to every module router | K1 |
| `settings.for_module(db, id)` | The module's typed, versioned settings | `cfg = await settings.for_module(db, "blog")` | K1 |
| `one_row_only(table)`, `for_saving(db, Model)` | A table that holds one row, and that row made safely on first save | A module's singleton config row | K1 |
| `rate_limit(rule, key=, scope=)`, `client_address(request)` | Per-IP or per-account limits; who a request comes from as they read it, an IPv4 address or an IPv6 /64 behind the host's proxy (decision 0071) | `rate_limit("5/15m", key="account")` | K1 |
| `crypto.seal / open` | Encrypts secrets at rest, with key rotation (`ENCRYPTION_KEYS`) | Stored API keys for a third party | K1 |
| `Problem(code, status, detail)` | The one error shape (section 7) | `raise Problem("blog.post_not_found", 404)` | K1 |
| `current_user`, `optional_user` | The signed-in user, or 401 / `None` | `user: User = Depends(current_user)` | K2 |
| `session_live(db, user_id, token_hash)` | Whether the account's session with that token's SHA-256 still counts, by the kernel's own rule: active, its epoch, inside its absolute and idle limits, a staff account's shorter ones once it holds a role but `member` (14.5). It reads and never touches the session: asking isn't a visit. For a module that holds a session's hash rather than a request (decision 0101) | community's live socket at each ping | Hooks |
| `device_label(user_agent)` | A browser in words, from what it says of itself: "Safari on iPhone", as the account page names a session (decision 0160) | What a fault was seen on | Hooks |
| `people.by_ids(db, ids)`, `people.at_address(db, address)`, `people.can(db, user_id, permission)`, `people.holding(db, permission, ids=None)`, `people.roles(db, ids)`, `people.Person`; `people.accounts`, `people.holders(*roles)` | Accounts and roles as a module may read them (decision 0105): people by id whatever their status, the one whose confirmed address it is, whether one holds a permission, every active account that does (an owner, or a role that grants it), and each one's roles by name. `accounts`, `Person`'s six columns, and `holders` are for a join or a filter in a module's own query. It only reads. A module's code MUST NOT name one of the kernel's tables, a foreign key to `auth_user` aside (section 10) | blog's authors, community's names and badges | K2 |
| `require_permission(key)` | 403 unless the user holds the permission | `Depends(require_permission("blog.post.publish"))` | K2 |
| `require_owner_or(permission)` | The resource's owner, or staff holding the permission (14.8) | Editing your own comment | K2 |
| `require_access(kind, *, param="id", permission=None)` | A lock on the thing the route's path names (hook 9, decision 0052): 401 `kernel.not_signed_in` signed out, 403 `kernel.no_access` unless the account is an owner, holds `permission` when it's given (so an editor previews what they manage), or a module that is on grants it a way in. Gives the `entitlements.Grant`, and counts as an access mark (`entitlement`) for the route audit. A `kind` that isn't `<module id>.<name>` is refused when the route is declared, and a `param` the path lacks is a 500 that opens nothing | `grant = Depends(require_access("downloads.file", param="file_id"))` | Hooks |
| `require_recent_auth(minutes=10)` | Forces a fresh sign-in for sensitive actions | Changing a payout account | K2 |
| `email.send(template, to, context)`, `email.Template` | Renders a template the module declares (in `emails.py`, named `<id>.<name>`; a site may reword it, and the kernel's own `kernel.*` mails too) and sends it through the site's adapter: SMTP, or Resend only where the host blocks SMTP (decision 0033). A template SHOULD give `label`, what staff call the email ("Order receipt"), and, where its code or link runs out, `lasts`, how long it works; a site's rewording keeps the `lasts` (decision 0128) | Welcome email | K3 |
| `email.queue_message(db, to, subject, text, html=None, headers=None, *, kind=None)` | A message the module rendered itself, queued in the caller's transaction as `email.queue` queues a template's: sealed, sent through the site's adapter by the worker, and retried as a template's is. The only headers it may add are RFC 8058's two, `List-Unsubscribe` and `List-Unsubscribe-Post`; another header, a line break in one, or a message past the kernel's bounds is ValueError before anything is queued (decision 0062). `kind` SHOULD say what it is, as a template's name does: without it the message counts as `other` (decision 0128) | A newsletter, each copy with its own unsubscribe link | Modules |
| `email.skipped(db, kind, to, reason)`, `email.outcome(db, message_id, state)` | What a module says of its mail to whoever watches it (hook 14, decision 0128), both in the caller's transaction and costing nothing when nobody does. `skipped`: the module chose to send `to` nothing, for a `reason` that is a key of its `emails.py`'s `EMAIL_SKIPS`, never free text. `outcome`: the provider's later word on a message, `delivered`, `bounced`, `complained` or `failed`, by the id the adapter answered (the Message-ID header by SMTP, Resend's own id), for whoever reads a bounce mailbox or a signed webhook: it reports every message it finds, its own or not | The newsletter says why a sign-up got no confirmation | Hooks |
| `email.Watch`, `email.Message`, `email.Ended`; `email.standing(db, ids)`, `email.retry(db, id, by=)`, `email.forget(db, ids)`; `email.about(kind)`, `email.skip_words(kind, reason)`, `email.REASONS`, `email.sends()` | For a module that keeps what became of the site's emails (hook 14, decision 0128). `Watch` is the base of `mail.py`'s `WATCH`. `standing` says where a queued message stands, for one whose worker died before it could tell; `retry` queues a failed one again, with the same id and with the kernel's audit entry, and answers False once its words are gone; `forget` wipes the words held for failed ones. `about` gives a kind's label and `lasts`, `skip_words` a skip's sentence. `REASONS` is every reason a message may fail for, the kernel's words and never the provider's; `sends` says whether the site has mail set up at all | `mail-log` | Hooks |
| `email.Check` | What `emails.py`'s `EMAIL_CHECKS` gives by kind: `async (db, message) -> str \| None`, asked by the worker just before each try to send one, on a session of its own, the module on or off (decision 0159). None sends it. A key of the module's `EMAIL_SKIPS` ends it unsent, which is no failure: `Ended` and `Standing` say `skipped`, with the key as the reason. One that raises, takes over 10 seconds or answers anything else holds the email for its next try | The newsletter asks whether the address is still on its list | Hooks |
| `storage.put / get / download / delete / signed_url / public_url`, `storage.signed_put / head / peek / copy`, `storage.begin_parts / signed_part / list_parts / join_parts / drop_parts`, `storage.list_files(after=, limit=, public=)`, `storage.read_range(key, start, length, public=, etag=)`, `storage.put_back(file, data, public=)` | S3-compatible file storage: a private bucket reached only through signed links, and a public one at its own address, whose origin `media-src` allows (15, decisions 0032 and 0070); a browser's PUT of one file signed with its type, length and `attachment`, what landed read back, and a copy made on the store's side (decision 0080); a file sent in parts, begun, signed, listed, then joined or dropped (decision 0115); and a bucket as a whole, for keeping a copy of the site's files elsewhere: every file by key, `limit` at a time, each `ListedFile` with its size, `etag` and time; part of a file, so a big one is never held whole, None once it's gone or, with `etag`, once it's another file; and one stored again as `head` said it was. These and `head` take any key a bucket can hold, since a file put there by hand is the site's too (decision 0126) | Uploads | K3 |
| `uploads.begin(db, module=, key=, content_type=, size=, max_bytes=, public=, filename=, by=, parts=False)`, `uploads.part_links(db, ticket_id, module=, by=, numbers=)`, `uploads.finish(db, ticket_id, module=, by=, looks_like=)`, `uploads.cancel(db, ticket_id, module=, by=)`, `uploads.key_of(db, ticket_id, module=, by=)`, `uploads.Ticket`, `uploads.Parts`, `uploads.PartLink`, `uploads.Landed` | A file too big for a route sent from the browser straight to the bucket (decision 0080): `begin` answers a ticket, `{id, url, headers, expires_at}`, for one key of the module's own, the PUT to start within 15 minutes and to land on the ticket's own key, `<module>/uploads/<ticket id>`, never the module's; `finish` copies it to the module's key on the store's side, checks the copy's size and type against the ticket's and its first 4 KB with `looks_like`, deletes both and answers 422 `kernel.upload_mismatch` if they differ, and spends the ticket in the caller's transaction, so a PUT sent after the check never reaches the module's file, answering `Landed {key, size, content_type, public, filename}`, `filename` the name the ticket signed into the download, read back by `storage.head` (decision 0083); 413 `kernel.upload_too_large` past `max_bytes`, STORAGE_MAX_BYTES or 2 GiB, 404 `kernel.upload_not_found` for another person's, another module's, a spent or an expired ticket, 409 `kernel.upload_missing` before the file lands, 503 `kernel.storage_off`. `finish` leaves the ticket's own key, so one whose transaction rolls back runs again; `begin` takes only a key that holds nothing. `cancel` takes a copy a finish rolled back left at the module's key too. `key_of` answers the key a person's own ticket of the module's is for, or None, for a module that checks it before a cancel (decision 0105). `kernel.prune_uploads`, hourly, deletes a ticket and what its own key holds once its day is out, spent or not, since a PUT may land long after it started, and an unspent ticket's copy at the module's key with it. With `parts=True` a file over 16 MB goes in parts of that size (decision 0115): the ticket has `parts {size, count}` and a null `url`, `part_links` signs 1 to 8 of them at a time for 15 minutes, each link for its part's number and exact length, again for each try (422 `kernel.upload_part` for one the file doesn't have), and `finish` joins them at the module's own key, with no copy, then checks the file as above; 409 `kernel.upload_missing` names in `missing` the parts that haven't landed or aren't their length, and `cancel` and the prune drop those nobody joined. The web's `sendFile(ticket, file, { links, sent, waiting, signal, finish })` sends either kind, three parts at once, and sends again what drops or goes quiet. The kernel has no route for it: the module answers through its own | `await uploads.begin(db, module="media", key=key, content_type="video/mp4", ...)` | Modules |
| `events.emit(db, name, payload)`, `@events.payload(name, v=)`, `@events.on(event, name)`, `events.listeners(name)` | Durable events between modules, declared in the module's `events.py`, emitted in the caller's transaction and delivered as jobs, at least once (section 11, decision 0036); `listeners` answers the modules that hear an event, in id order, those MODULES allows, switched on or not, for a module that offers only what another does with its event (shop's Delivers, decision 0087) | `blog.post.published` | K3 |
| `jobs.enqueue(db, name, payload, run_at=, key=, sealed=)`, `@jobs.handler(name)`, `@jobs.scheduled(cron, name)`, `jobs.oldest(db, name)` | Background and scheduled work, declared in the module's `jobs.py` and queued in the caller's transaction, run at least once with retries; `email.queue` puts mail on it (decision 0035). `oldest` answers when the oldest job of a name that may still run was enqueued, or None: queued (a switched-off module's wait), running, or dead with its payload, which an admin may retry until it's pruned. A sealed payload is wiped when its job ends, but for an email that failed while a module watches the mail (hook 14): that one stays sealed, up to 30 days, so staff can send it again (decision 0128). A job's enqueue time is the kernel's clock's, and an event's delivery is stamped with the instant it was emitted. An event's delivery is its listener's job, so a module keeps what a late delivery needs until then (decision 0100). A restore holds every job still to run: failed as `HeldByRestore`, its payload kept, for staff to Retry or Discard (hook 13, decision 0126) | A weekly digest | K3 |
| `audit.record(db, action, actor=, target=, subject=, result=, details=, request=)` | An append-only audit entry, added to the caller's transaction: `<owner>.<name>` actions, a `(kind, id)` target, details of ids and counts, never a secret or an address (14.10, decision 0037) | Role changed | K3 |
| `notifications.notify(db, user_id, key, context, link=)` | A notice in the site and by email, each by the person's choice for that key (module.json's `notifications` gives the default), written in the caller's transaction; each key has an email template of its name, whose subject is the notice's title; every notice email has one-click unsubscribe (RFC 8058) for that key (decision 0038) | Someone replied to your comment | K3 |
| `notifications.notify_holders(db, permission, key, context, link=)` | `notify` for every active account holding the permission, by the owner's role or a role that grants it, each once and by their own choice for the key; it answers the people it reached (decision 0059) | A contact message came in | Modules |
| `moderation.report(db, target, reporter=, reason=)`, `@moderation.kind(name, actions=)`, `moderation.screen / hold / act`, `Depends(moderation.can_post)` | Reports on what a module declares reportable (in `moderation.py`, each kind describing its thing, hiding or deleting it, and showing again what was held when staff dismiss the case), one case per thing in the staff queue, word and link filters that hold text and never drop it (`moderation.FILTER_REASONS`: `term`, `domain` and `links`, and `new_member` and `repeat` for a module's own checks, decision 0085), and actions (dismiss, hide, delete, time out, ban), all audited and told to the author. Acting needs `kernel.moderation.act` (admin and editor by default; decision 0031); a ban, which suspends the account, also needs `auth.user.suspend` (decision 0039). The admin's Moderation queue (`/admin/moderation`, decision 0078) lists them: a case keeps `Item.what` and `Item.author_name` from its opening (else its kind's `label`), names its author with their earlier cases, leads with the reason most reported and lists the `actions` the person asking may take; the list takes `status=handled` and `order=oldest` and answers its counts, `reported_before` and how much the filters hold; an action with no reason takes the leading one (`spam` for a hold); the moderators' log names its people; the Dashboard has its card and `kernel.reports_waiting` | A reported comment | K3 |
| `server_copy.Pages`, `Page`, `Moved`, `Entry`, the builders (`h1`, `h2`, `h3`, `p`, `ul`, `link`, `time`, `section`, `article`, `cleaned`), `server_copy.identity(db)` | A module's public pages, readable without JavaScript: its `server_copy.py`'s `PAGES` answers `page(db, path, params)` for each address its `routes.public` patterns match with the page's head, words and JSON-LD (or a move, or None for a 404), from the same rows its API reads, and lists them for the sitemap; the builders escape every value and nh3 cleans the finished words; `identity` is the site's name and the settings section `kernel.site` (section 9, decision 0041). A page's `thing`, `(type, id)` as item references name it, says what it's about, and a module's `server_copy.py` `PARTS`, a `server_copy.Part` whose `words(db, type, id)` answers words or None, adds them after the page's own while the module is on, each read in a savepoint so a part that fails leaves the page (decision 0069) | A blog post's page, its comments a part | K3 |
| `server_copy.listed(db)`, `server_copy.read(db, path)`, `server_copy.editors(db, paths)`, `server_copy.hidden()`; `server_copy.Pictures`, `server_copy.Picture(url, width, height)` | The site as a visitor who isn't signed in gets it, with no request made (section 9, decision 0149). `listed` is every page `sitemap.xml` lists, each with whose it is. `read` is what the site answers at an address now: `page`, with its title, description, picture, words and the rest as served; `file`; `closed`, behind a sign-in; `moved`; `none`, a 404; or `failed`. Both raise `NotServed` in a worker that wasn't given the site's pages. `editors` says where in the admin each of these pages is written, for those with a search source and a `revisions.Source` that names its `link`. `hidden` is whether the site asks not to be indexed. A module's `server_copy.py` `PICTURES`, a `Pictures` whose `picture(db, path)` answers a `Picture` or None, is the picture made for a page with none of its own | `seo`'s nightly look: `page = await server_copy.read(db, "/about")` | Modules |
| `server_copy.Finder`, `server_copy.By`; `Moved(..., away=True)`; `server_copy.own_path(url)`; `Read.away`, `Read.found`, `read(..., whole=False)` | Where an address the site doesn't have went (hook 17, section 7, decision 0154). A module's `Finder.find(db, path, by)` is asked once nothing on the site answers `path`, decoded and with no query, and gives a `Moved` or None. `by` is `person` or `search` for a visit, by what the browser or the crawler says of itself, and None for a module that only reads the site and a visitor that says neither: only with a `by` may it write, and the kernel commits. `away` is a move to an `https` address on another site, which the visitor's query never goes along to. `own_path` is what a whole address is on this site, the names it used to have among them, or None for one elsewhere. `Read.away` and `Read.found` say of a move that it leaves the site and that a finder gave it; `whole=False` says a page is there without making its words | `redirects`; whatever reads the site follows old addresses too | Modules |
| `server_copy.Files`, `server_copy.File(body, media_type)`, `server_copy.Alternate(title, path, media_type)` | A file a module makes when it's asked for (hook 19, section 7, decision 0161), at the addresses in its module.json's `routes.files`. `Files.file(db, path, params)` answers a `File`, a `Moved` or None, for anyone, and `Files.alternates(db)` names the ones every public page's head tells readers of (`<link rel="alternate">`). A `File` is never HTML: a page is `Pages`' | `feeds`' `/feed` | Modules |
| `server_copy.preview(db, content_type, content_id)`, `server_copy.Preview(url, title, description, image, image_from, text)`; `search.public_document(db, content_type, content_id)` | A public thing's link preview, named by its content type (`blog.post`) and id: its path from the type's search source (read from its rows, and only while the public may see it), its own title, and the description and image the server copy's page at that path gives, the image absolute and the site's social card when the page has none, with `image_from` saying which (`page`, `made` or `site`). Its `text` is the thing's own words whole, cleaned, when its page gives them as `Page.text`, without its title or what's around them, and None when the page is more than words (decision 0161). None for a type no module searches, a thing that isn't public, its module off, a path its own module doesn't answer, or a move or a 404 there. It's how a module shares another's content while importing nothing of it (decision 0067) | `social`'s Share card: `card = await server_copy.preview(db, "blog.post", post_id)` | Modules |
| `await ai.client(db)`, `Writer.write(task, style=, max_tokens=, effort=, seconds=, schema=)` | The site's Anthropic client with the key in use: one saved in Settings → AI (`kernel.ai`, sealed) wins over the host's `ANTHROPIC_API_KEY`. It asks for the model in use, `await ai.model_in_use(db)`: one picked in Settings → AI from Anthropic's newest Opus, Sonnet and Haiku wins over `ANTHROPIC_MODEL` (decision 0064). Every task sends the site's writing rules (`kernel.writing`) first, then the chosen writing style. 503 `kernel.ai_off` without a key; 502 `kernel.ai_failed` in plain words. The editor's Write with AI is the kernel's `editor.tools` entry, for `kernel.ai.write` (decision 0058). `Depends(ai.budget)` is one call against `AI_RATE_LIMIT`, the budget a person's AI tasks share, a module's too (decision 0065) | A generated cover: `writer = await ai.client(db)`, `dependencies=[Depends(ai.budget)]` | Modules |
| `svg.clean(text, width=, height=)`, `await svg.png(svg, width=, height=)`, `svg.Refused` | A model's SVG made safe (decision 0065): the first `<svg>` in an answer rebuilt from an allowlist of elements and attributes and written out by the kernel, links only to an `#id` in the drawing, every `font-family` Inter; `Refused(reason)` for a DOCTYPE or an entity, over 100 KB, 5,000 elements or 32 levels, or nothing drawn, in words for the model's repair try. `png` renders a cleaned drawing with resvg and the kernel's own Inter (OFL-1.1), never the system's fonts, in a process of its own that is stopped at 10 seconds | `cleaned = svg.clean(answer, width=1200, height=630)`; `await svg.png(cleaned, width=2400, height=1260)` | Modules |
| `markdown.render(text)`, `markdown.plain(text)`, `markdown.excerpt(words, limit)` | What a person writes in Markdown made HTML on the server: python-markdown, then nh3 to `server_copy.cleaned`'s allowlist, an `h1` made an `h2`; the words alone for search and an empty description; words cut at a word. A module renders per read and caps a body's length itself; the kit's `MarkdownEditor`, `Prose` and `SearchFields` are its screens (decision 0055) | A page's body | Modules |
| `lifecycle.Publishable`, `lifecycle.publish / schedule / unpublish(db, row)`, `lifecycle.visible(Model)`, `lifecycle.columns() / table_args(table)` | Draft, scheduled and published for a module's public content (hook 1, decision 0052): the mixin's three columns, CHECK and due index; publish and unpublish emit `kernel.content.published` and `kernel.content.unpublished` in the caller's transaction; the kernel's `kernel.publish_due` publishes what's due every minute, dated at its time; `visible` is the one WHERE for what the public sees; `columns` and `table_args` write the same in a migration | A scheduled post | Hooks |
| `lifecycle.kinds(db)`, `lifecycle.newest(db, types, each=)` | What's new, whichever module it's from (decision 0161). `kinds` is each type the modules on publish, a `Kind` with its `type`, its `label`, and its module's id and name. `newest` is the last so many of each of those types that the public may see, a `Live(type, id, published_at)` each, all together and the newest first, by when each first went public. What a thing says is its page's to answer: `server_copy.preview` | `feeds`: `await lifecycle.newest(db, ["blog.post"], each=20)` | Modules |
| `taxonomy.tag(db, type, id, vocabulary, slugs)`, `taxonomy.terms_for(db, type, ids)`, `taxonomy.tagged(type, vocabulary, slug)`, `taxonomy.untag_all(db, type, id)` | Terms on a module's content from the vocabularies its manifest declares (hook 2, decision 0052): `tag` sets a thing's terms in one vocabulary to exactly those slugs in the caller's transaction, making any missing; `terms_for` answers each id's; `tagged` is a select of the ids holding a term, for `Model.id.in_(...)`; `untag_all` is for deleting the thing. The terms are public at `GET /api/kernel/terms?vocabulary=` while a module declaring the vocabulary is on, and staff holding `kernel.taxonomy.manage` (admin and editor by default) add, rename, move and delete them, audited | A post's topics | Hooks |
| `search.Source`, `search.Document(type, id, title, body, path)`, `search.index(db, doc)`, `search.remove(db, type, id)` | Site search over every module's public content (hook 3, decision 0052): a module's `search.py` gives a source for each content type its manifest lists with `search: true`, answering one thing (`document(db, id)`, None when it's gone or not public) and all of them (`documents(db)`, for a reindex). The kernel indexes content with lifecycle itself, hearing `kernel.content.published` and `.unpublished`; `index` and `remove` are for content without lifecycle and for an edit of what's published, in the caller's transaction, and `index` keeps out a row that isn't published. The job `kernel.search_reindex`, run on demand, rebuilds the index. The public searches at `GET /api/kernel/search?q=&type=&cursor=&limit=` (30 a minute from one address): the modules that are on, ranked in `SEARCH_LANGUAGE` (default `english`), the title above the body, each hit with a plain-text snippet | A site's search box | Hooks |
| `refs.Source`, `refs.Ref(id, title, line, image, path, live, open=True, caution=None, changed=None)`, `refs.types(db)`, `refs.find(db, type, ids, *, pin=False)`, `refs.pick(db, type, q, cursor=, limit=)`, `refs.UnknownType`; `refs.Pointer`, `refs.Use(label, link)`, `refs.uses(db, type, ids, *, deleting=False)`, `refs.LOCK_CLASS`, `refs.lock_key(type, id)`; `refs.Pages`, `refs.pages(db, ids)` | What another module may point at (hook 11, decision 0072; hook 9 is entitlements, below, and 10, profile tabs, is still to come): a module's `refs.py`'s `REFS` gives a source for each type of thing, `<id>.<name>` with a `label`, answering the things among some ids (`find`, drafts too, each with `live`, and `open`, whether people may respond to it now, such as a post's "Allow comments", decision 0069; `caution`, words that go wherever the thing is offered, such as a dish's allergen line, which a module that offers the thing as a choice SHOULD show with it; and `changed`, when its people last put it right, a time with its zone, or None, so a module that wrote something about the thing can keep it and ask for another look once it's different, decision 0125; an id left out is gone) and a page to choose from (`pick`, matching `q`). A module that points stores `{type, id}` and asks `kernel.refs`, never the module, so neither requires the other. Only the modules that are on are asked: any other type is `UnknownType`. `find` takes at most 200 ids and answers only those asked; `pick` takes 1 to 50 a page and a query `q` of at most 200 characters, and refuses a source's page past its limit or holding anything but `refs.Ref`. The start refuses what isn't a `refs.Source`, a type that isn't the module's own `<id>.<name>` of at most 80 characters, a source without a `label`, and a type two modules give. The kernel has no route of its own for it: the module that points answers through its own, under its own permission. A module that points MAY also say where it places things (decision 0081): `refs.py`'s `USES`, each a `refs.Pointer` answering `uses(db, type, ids)` with a list of `refs.Use` for each id placed; `refs.uses` asks the pointers of the modules on, each id once, at most 200, answering only those asked, and refuses an answer that isn't lists of `refs.Use`. The module that owns the things reads it for "Used in", and holds a delete while there's any. A save and a delete of the same thing queue rather than race (decision 0092): a module that gives `USES` MUST check each thing it newly stores with `find(..., pin=True)`, in the transaction that stores it, which locks each thing, shared, before its source is asked; a module that holds a delete MUST lock its own row, then read `uses(..., deleting=True)` in the transaction that deletes, which locks each thing alone before the pointers are asked. So a delete waits for every pin held and then sees its use, and a pin asked meanwhile waits, then finds the thing gone; pins never wait for each other. Each lock is `pg_advisory_xact_lock_shared` or `pg_advisory_xact_lock` on `(refs.LOCK_CLASS, refs.lock_key(type, id))`, `type:id`'s crc32, held until the transaction ends and taken in the keys' order, after the checks; a read for display passes neither and takes none. A module with a public page for a person MAY say which account each belongs to (decision 0090): `refs.py`'s `PAGES`, each a `refs.Pages` answering `pages(db, ids)` with a `refs.Ref` for each account among `ids` whose page the site shows now, `path` its page. `refs.pages(db, ids)` asks the modules on in their id order, each only for the accounts still without a page, so the first page wins; at most 200 ids, each asked once; it drops an answer for an account not asked, one not `live` or without a `path`, and anything but a `refs.Ref`. A source that fails, or answers what isn't a mapping, gives no page, logged by its module and its error's type, never its message, each asked in a savepoint. The start refuses what isn't a `refs.Pages`. A module that shows the link MUST show it only beside the name it already shows for that account | Hooks |
| `entitlements.Source`, `entitlements.Subject(user_id, email)`, `entitlements.Grant(reason, until=None)`, `entitlements.Offer(label, link)`, `entitlements.check(db, kind, resource_id, subject, *, permission=None)`, `entitlements.granted(db, user, kind, resource_ids, *, permission=None)`, `entitlements.subject_of(user)` | What a module can open for a person (hook 9, decision 0052): a module's `entitlements.py`'s `GRANTS` gives a source for each kind of thing it grants a way in to, `<module id>.<name>` of the thing locked and possibly another module's, listed in its manifest's `grants`; `grant(db, subject, resource_id)` answers a `Grant` or None, and `offers(db, resource_id)` how to get in (an `Offer`: words and a path on the site). A module that locks a thing asks `require_access` on its route, or `check` (one id) and `granted` (which of at most 200 ids) in code, for a list or a socket, and never imports the module that opens it. An owner passes every lock, and so does a holder of the `permission` a lock names; otherwise the modules that are on are asked in id order and the first grant wins, and a kind no module on opens is denied. `Subject.email` is the account's address only once it's confirmed (`subject_of`), so a guest's purchase kept by address can't open for whoever registers it first; a module holding an address it has proved another way may ask with `Subject(None, address)`. A source that raises, or answers anything but a `Grant` or None, is no grant, logged by its module and its error's type, never its message, and each is asked in a savepoint of its own. A grant is a check, never a spend: a module that counts uses spends in its own transaction and checks there again. The start refuses what isn't a source, a kind that isn't `<module id>.<name>` of at most 80 characters, a kind a module gives twice, a source whose kind the manifest's `grants` doesn't list and a listed kind with no source. The kernel keeps no table, no migration and no permission: a grant lives in the granting module's own tables, and entitlements are not 14.8's permissions. `GET /api/kernel/access?kind=&id=` (public, 60 a minute, never cached) answers `{granted, offers: [{module, label, link}]}`, the offers empty once granted and any whose link isn't a path on the site dropped | `await entitlements.check(db, "downloads.file", file_id, entitlements.subject_of(user))` | Hooks |
| `site_options(module_id)` | What the site's code gives a module (hook 12, decision 0082): a value of the type the module's `__init__.py` names as `SITE_OPTIONS`, from the site's `app/site/options.py` through `create_app(options=)`, or None when the site gives none. The start refuses an id that isn't installed, a module that takes none, and a value that isn't its type | `players = site_options("featured")`, then `isinstance(players, Players)` | Hooks |
| `seed.Context`: `module`, `now`, `random`, `user(role)`, `put_image(name)` | What a module's `seed.py` is given (hook 4, decision 0052): a fixed clock (2026-01-01 12:00 UTC), a `random.Random` seeded with the module's id, the seeded account for a role (`seed-<role>@example.com`, verified, with no password and `member` too; never `owner`), and a one-colour PNG in the public bucket at `<id>/seed/<name>.png`, its key answered at once and the file stored once the run commits | `author = await ctx.user("editor")` | Hooks |
| `bot.verify(request, proof, form=, db=)`, `BotProof`, `bot.Pass`, `bot.Held` | The bot check for a public form (hook 5, decision 0052): the body's `bot: BotProof \| None` (`{website, elapsed_ms, token}`, each optional; annotate it with `kernel.BotProof`, since a field named `bot` hides the module) judged by the provider the settings section `kernel.bot` names: the kernel's `form` by default (VybeSite's trap field and three-second fill), or a module's `__init__.py` `BOT_PROVIDER` while its module is on. `Pass()`, or `Held(reason)`: `honeypot`, `too_fast`, `not_from_form`, `provider_error` or a provider's own | `found = await bot.verify(request, body.bot, form="contact.inquiry", db=db)` | Hooks |
| `privacy.Subject`, `privacy.export(db, subject)`, `privacy.erase(db, subject)`, `privacy.archive(files, at=)` | What every module holds about a person (hook 7, decision 0052): `export` asks every installed module's `export_user_data`, on or off, in id order, and refuses an answer that isn't lists of objects by name; `erase` runs every `delete_user_data` in the caller's transaction (for K2's step 11); `archive` is the ZIP of `<name>.json` files the account's export stores | `rows = await privacy.export(db, privacy.Subject(user.id, user.email))` | Hooks |
| `recovery.settle(db, copied_at, *, erased=())`, `recovery.Settled`, `recovery.SettleFailed` | Makes a database restored from a copy safe to start the site on (hook 13, decision 0126), for whatever restores one, before anything else runs on it, and never on a live site's own. In the caller's one transaction: holds every job still to run, ends every session and uses up every one-time link and code the site sent (a second factor comes back as it was, with its recovery codes), erases again each account in `erased` the copy still holds, starts over the wait of an account that was leaving or unconfirmed at the copy, then runs every installed module's `settle`, on or off, in id order. `Settled` is the counts and `left`, plain sentences for a person; `SettleFailed` names the module that raised, and the site must not start on that database | `settled = await recovery.settle(db, copied_at, erased=ids)` | Hooks |
| `revisions.before(db, type, id)`, `revisions.keep(db, type, id, by=)`, `revisions.trash(db, type, id, by=)` | What a module's service says of a thing staff write (hook 15, decision 0134), each in the caller's transaction, the thing's row locked first: `before` when a save hasn't changed it yet, `keep` once it has, `trash` when a delete is about to take its rows away. A type with no source in an installed module's `revisions.py` raises `revisions.Unknown` | `await revisions.keep(db, "blog.post", post.id, by=staff.id)` | Hooks |
| `revisions.Source`, `revisions.Fields`, `revisions.Restored`; `revisions.trashed(db, type, ids)`, `revisions.forget(db, type, id)`; `taxonomy.by_ids(db, ids)`, `server_copy.routes()` | What a module's `revisions.py` gives for each type it keeps (section 7), and what it may need: a term it kept by id, whatever staff call it now, and the start's route table, to ask who has an address, or None in a process that serves no pages. Others ask: `trashed` answers which of `ids` are in the trash or inside something that is, for a clean-up that must leave them alone, and `forget` ends a thing's versions and its place in the trash for good, for a module's `delete_user_data` | `held = await revisions.trashed(db, "discography.track", ids)` | Hooks |
| `outside.client(timeout=10, user_agent=, at_once=10)`, `outside.Refused` (`.why`), `outside.NoSuchHost`, `outside.is_public(address)`; `outside.use(transport)` | An httpx client for an address a person typed (section 7, decision 0150). Each request, a move's next one included, is asked only over `http` or `https` on its usual port, with no name or password in the address, and only when every address its host has is a public one; it connects to an address it looked up, never to the name again. No proxy, no cookie, no move followed by itself, and no connection used twice. Its two errors are httpx's own. `use` puts another transport behind the guard for tests and the harness, where no name is looked up and nothing leaves the machine | link-check asking whether another site's page is still there | K5 |
| `proof.about(db, purpose)`, `proof.Given` (`.proofs`, `.failed`); `proof.Proof(sold=, delivered=, used=, agreed=, gaps=, carrier=, tracking=, shipped_at=, address=, ip=, link=, buyer=)`, `proof.Fact(words, at=)`, `proof.Buyer(user_id=, email=)` | What the site can show of a sale when somebody outside it asks, such as a buyer's bank (hook 16, decision 0153). `purpose` is the sale's, as payments keeps it (`shop.order:<id>`). `about` asks each module that's on, one at a time in id order, each in a savepoint: `proofs` is what they answered, by module id, and `failed` names the ones that couldn't, so nobody takes a missing part for one that was never there. A `Proof` is what one module recorded, and when: what was sold, how it reached the buyer, what they used of it, what they agreed to, the parcel. `gaps`, what the site hasn't done yet, is for the person who answers and never for the bank. It names people and where they live, so whoever asks shows it behind a permission of its own | `for id, given in (await proof.about(db, purpose)).proofs: ...` | Hooks |
| `attention.Item(key, tone, what, why, label, to, permission=)`, `setup.Step(key, title, why, link, permission, done)` | The Dashboard's parts (hook 8, decision 0052): a module's "Needs you" items, each keyed `<id>.<name>` and shown only to those who hold its `permission`, the worst tone first; and its setup steps, each a page on the site with a permission and `async done(db) -> bool`, checked as the Set up card is read. The start refuses a step named outside its module, linking off the site, naming a permission nothing declares, or with a `done` that isn't `async` | `SETUP = (setup.Step("payments.connect", "Connect Stripe", ..., done=connected),)` | Hooks |
| `Answer`, `answer(Model, content)`, `Id`, `When` | The base of every route's answer model, which refuses keys it doesn't name, and the JSON response built through one for a route that sets a cookie or header (section 7, decision 0042) | `@router.get("/posts", response_model=Posts)` | K4 |

**Backend, for the site.** What a site's `backend/app` uses to build itself; modules don't need these.

| Name | Gives | Since |
| --- | --- | --- |
| `create_app(modules=, config=, site=, options=)` | The site's FastAPI app: the kernel, the modules, their routes, settings and CSP hosts, from K5 the site's own pages (`server_copy.SitePages`, section 9), and from hook 12 what its code gives its modules (`options=`, its `app/site/options.py`'s `OPTIONS` by module id, decision 0082). A worker of its own (`kernel.worker.create_worker(modules=, options=, site=)`), the seed and the owner's link start with the same; `site` lets its jobs read the site's pages (`server_copy.read`, decision 0149) | K1 |
| `load_module(manifest)` | A module built from its `module.json` and its package's fixed names (decision 0009), as the harness and every site build theirs | K5 |
| `Database(url)` | The engine and session factory `create_app` uses | K1 |
| `InstalledModule`, `Manifest` | A module as the app is built from it: its manifest, `router`, `Settings`, `CSP` and, from K3, its emails, jobs, events, reportable kinds and `pages` | K1 |
| `seed.run(db, installed, site=)` | The seed data of every installed module that has a `seed.py`, each after those it requires (ties by id), then the site's own last, in one transaction it commits; it answers the ids seeded and is audited as `kernel.seed.ran`. `seed.Refused` unless `MECHFRAME_ALLOW_SEED=1` is in the process's environment (hook 4, decision 0052) | Hooks |
| `__version__` | The kernel's version, which the public surface follows under semver | K1 |

**Front end (TypeScript)**

| Name | Gives |
| --- | --- |
| `useSession()` | The user, their roles, and `can(permission)` for showing or hiding UI |
| `SESSION_KEY` | The session's place in the query cache, read with `queryClient.getQueryData(SESSION_KEY)`, for a part that must know who's signed in at the moment it acts, not at its last render (decision 0068) |
| `api`, `useApiQuery` / `useApiMutation` and `apiQueryOptions` | The client, typed from the generated schema and wrapped in TanStack Query, for the kernel's paths; any answer but a success throws an `ApiProblem`; a query reads only, and a refusal (4xx) isn't retried (decision 0042) |
| `createApiClient<paths>()` | A module's own typed client and hooks, from its `openapi.json` |
| `<RequireAuth>`, `<RequirePermission>` | Route guards; `RequirePermission` takes a `Permission` |
| `Permission`, `holds(can, permission)` | One permission's key, or any one of several, `{ anyOf: [...] }`, for a page whose sections each need their own; and whether someone `can` passes it, none given passing (decision 0097) |
| `signInFor(path)` | The sign-in page's address that brings the person back to `path`, a path on this site, as `RequireAuth` sends them (decision 0068) |
| `useModuleEnabled(id)` | Whether a module is switched on |
| `useSettings(id)` | The module's settings, read-only on public pages |
| `BotFields`, `useBotProof()` | A public form's bot check (hook 5): `<BotFields {...bot.fields} />` draws the trap, off the page, out of the tab order and `aria-hidden`; `bot.proof()` is the `{website, elapsed_ms}` to send as `bot` |
| `ColorSchemeButton`, `useColorScheme()` | Light and dark, on a site that offers both (section 8, decision 0148): the button for a site's own header, and `{scheme, chosen, choose(next)}` for a part of its own, `choose(null)` going back to the device's. Nothing drawn, and null, on a site that names one theme |
| `useAccess(kind, id)` | Entitlements (hook 9): `{granted, offers, loading}` for the thing `id` of `kind`, read from `GET /api/kernel/access`. `granted` is false while it loads and when the server can't be asked, a visitor is never granted but gets the offers, and it asks again as the person who signs in or out, so the last person's answer never stands for the next. It only decides what to draw: the locked route checks every time |
| `useConsent(category)`, `<ConsentGate category fallback>` | Consent (hook 6): `{granted, grant(), withdraw()}` for `necessary`, `analytics`, `marketing` or `media`, and the gate that holds a third-party script or iframe until its category is granted, drawing `fallback` (or `fallback(grant)`, an embed's facade) meanwhile. `necessary` is always granted, every category is while CONSENT_MODE is `off`, and none but `necessary` until the site is read |
| `defineModule({...})` | Registers routes and slots, and the link slots it loads from its own API (section 8, decision 0056) |
| `defineSite({...})` | The site's own pages and slots, for `mountApp({ modules, site })`: always on (section 8, decision 0048) |
| `sayAi(error)` | An AI task's failure as one sentence: the kernel's own words for its 502s, the editor's for `kernel.ai_off`, `kernel.ai_key_unreadable` and a 429 (decision 0065) |
| `<History type id version unsaved onRestored />` | In an editor's bar: the thing's versions, each beside what's there now, and Bring this back (hook 15, decision 0134). `version` is the editor's own, `unsaved` whether it holds changes that would be lost, which the dialog warns of; `onRestored` hears `{version, left_out}` and reads the thing again |
| `useTrashNote()` | `({ type, id, title })`: the note after a delete, with Undo, which brings the thing back as a draft and says what couldn't come (hook 15, decision 0134). Trash has the same Restore, so the note is never the only way |
| `AdminPage` | An admin page's header, a module's too: its title, one line, its actions, the head's title and the breadcrumb's last part (decision 0044) |
| UI kit | Button and LinkButton, Field with Input, TextArea and Select, Switch, Card, Pill and Chip, Attention, StatCard, Accordion, Tabs, Table, Dialog, UnsavedDialog with `useUnsavedGuard` and `useLeaveGuard`, SaveBar, SaveConflict, SectionHistory, Toast (`useToast`, whose note may name `returnTo`, where focus goes when its Close is pressed, and one `action`, `{label, run}`, a button in the note, which then stays 10 seconds, not 8, and longer while the pointer or the keyboard is in it, decision 0134), EmptyState, LoadError, ErrorBoundary, RouteFocus, ScrollMemory, ItemPicker and ItemSearch (finding any of the site's things, by the module's own `find`, decision 0155), SortList (rows put in an order of their own, by finger, mouse or keyboard, decision 0156), UploadBox and UploadBar with `fileSize` (files chosen, dropped, pasted or photographed, and how far each has got, decision 0157), DatePicker with `isoOf`, `localOf` and `timeProblem` (a day or a time from plain choices, always saying whose time zone, decision 0158) and Icon (`kernel/web/src/ui/README.md`); the behavior ported from VybeSite, the look drawn from the Vibrant Mindz admin boards on the theme's tokens |

```mermaid
flowchart TB
  subgraph B["Bindings: one UI per platform"]
    web["Web (v1)"]
    ava["Avalonia desktop (later)"]
    mob["Mobile (later)"]
  end
  subgraph M["Modules: data, services and API (talk to each other only through events)"]
    blog["Blog"]
    chat["Chat"]
    pay["Payments"]
    more["More modules"]
  end
  subgraph K["Kernel: always installed (lifted from VybeSite)"]
    auth["Auth, sessions"]
    users["Users, roles"]
    settings["Settings"]
    db["Database"]
    email["Email"]
    notif["Notifications"]
    storage["File storage"]
    events["Events, jobs"]
    mod["Moderation"]
    audit["Audit log"]
    sec["Security"]
    sw["Module switch"]
  end
  B -->|"HTTP API, typed by openapi.json"| M
  M -->|"Kernel public API only"| K
```

Each platform's UI calls the same HTTP API, modules reach only the kernel's public surface, and auth is the kernel's core.

## 7. Backend rules

Routers stay thin, services hold the logic, and modules never reach into each other. The rules below are what `mechframe check` and code review enforce.

**Files.** `models.py` (SQLAlchemy), `schemas.py` (Pydantic in and out), `service.py` (logic), `router.py` (HTTP). These are optional: `events.py`, `jobs.py`, `server_copy.py` (section 9), `public.py` (what other modules may call), `emails.py` (its email templates), `moderation.py` (what people may report, decision 0039), `lifecycle.py` (its publishable content, decision 0052), `search.py` (what site search finds, decision 0052), `refs.py` (what another module may point at, decision 0072, and where it places other modules' things, decision 0081), `entitlements.py` (what it can open for a person, decision 0052), `seed.py` (its seed data, decision 0052), `privacy.py` (what it holds about a person, decision 0052) `dashboard.py` (its setup steps and "Needs you" items, decision 0052), `recovery.py` (what a restored copy must not do again, decision 0126), `mail.py` (what it does about each email the site sends, decision 0128), `revisions.py` (what staff write whose versions it keeps, decision 0134) and `proof.py` (what it can show of a sale, decision 0153). The kernel finds a module's parts by fixed names: `router.py`'s `router`, `schemas.py`'s `Settings` and `OWN_ROUTE` (decision 0086), `__init__.py`'s `CSP` (decision 0009; an entry's third item is its consent category, decision 0052), `BOT_PROVIDER` (a bot check, decision 0052) and `SITE_OPTIONS` (the type of what the site's code gives it, decision 0082), `emails.py`'s `EMAILS` (decision 0033) and `EMAIL_SKIPS`, why it sends nothing on purpose, `{key: sentence}` (decision 0128), and `EMAIL_CHECKS`, what's asked just before one goes (decision 0159), `mail.py`'s `WATCH`, an `email.Watch` (decision 0128), `server_copy.py`'s `PAGES` (decision 0041), `PARTS` (decision 0069) and `PICTURES`, a `server_copy.Pictures` (decision 0149), `lifecycle.py`'s `PUBLISHABLE`, `search.py`'s `SEARCH`, a tuple of `search.Source`, `entitlements.py`'s `GRANTS`, a tuple of `entitlements.Source` (decision 0052), `seed.py`'s `seed`, an `async def seed(db, ctx: seed.Context) -> None`, `privacy.py`'s `export_user_data` and `delete_user_data`, each `async def (db, subject: privacy.Subject)`, and `dashboard.py`'s `ATTENTION`, `async (db, user) -> list[attention.Item]`, `SETUP`, a tuple of `setup.Step` (decision 0052), `recovery.py`'s `settle`, `async def (db, copied_at) -> Sequence[str] | None` (decision 0126), `revisions.py`'s `REVISIONS`, a tuple of `revisions.Source` (decision 0134), and `proof.py`'s `PROOF`, `async def (db, purpose) -> proof.Proof | None` (decision 0153).

**Request bodies.** The kernel refuses a body over MAX_BODY_BYTES (1 MB by default) with 413 `kernel.too_large`. A module whose route takes more, such as an upload, lists it in `__init__.py`'s `BODY_LIMITS` as `(method, path under /api/<id>, bytes)`, at most 64 MB. Those routes take up to that while the module is on (decision 0054).

**The site's options.** A choice the site's code depends on, rather than one its owner makes, is an option: which players featured holds and where on the site each shows, since one of the site's pages draws each. A module that takes options gives the type it takes as `__init__.py`'s `SITE_OPTIONS` and names it in its `MODULE.md`; the site gives a value of it in `backend/app/site/options.py`'s `OPTIONS`, by module id, to `create_app(options=)` and to every other process it starts. The type MUST check its own value as it's made, so a site with a bad one fails at its import. The module reads it with `kernel.site_options(id)`, None when the site gives none, and MUST then work as it would with no site code (featured keeps New player). The start refuses an id that isn't installed, a module that takes none, and a value that isn't its type. An option is never a setting: what an owner changes on the admin stays the module's `Settings` (decision 0082).

**Routes**

- Mounted at `/api/<id>`, with admin routes under `/api/<id>/admin`. Every other address is the kernel's: its files (`/sitemap.xml`, `/robots.txt`, `/llms.txt`), the built web app's files, and the pages of section 9, matched by module.json's `routes.public` and `routes.member`. With `DEBUG` on, FastAPI's own pages of the API are at `/api/kernel/docs`, never at `/docs`, which is a module's or the site's to use (decision 0146).
- The kernel puts `require_module(id)` in front of every module router.
- **A way out always works** (decision 0159). A module whose emails a person can stop MUST mark the route that stops them, and the mail client's one-click address, `opt_out`; list the page the link opens in module.json's `routes.while_off`; and give an `EMAIL_CHECKS` entry for each such kind of email, so one already queued isn't sent after they've gone. The way out MUST need no sign-in, and MUST NOT depend on a job or an event, which wait while the module is off. Nothing else may be `opt_out`: `tests/test_ways_out.py` lists every one. A notice the kernel sends (`kernel.notifications`) has all three already.
- Every route MUST declare its access: public, member or a permission. A test fails any route that declares none.
- Nothing changes state on GET, with one exception: an admin read may make, or bring up to date, the rows the site's code names through its options, idempotently and audited, with nothing in the request deciding what's written (decision 0077).

**Between modules**

- A module MUST NOT import another module, except through that module's public surface: `public.py` on the backend and `web/public.ts` on the front end, and only when it is listed in `requires.modules`. This is how a blog post shows `<Comments>`.
- The backend imports it by package (`from media import public`); the front end as `@/modules/<id>/public`, which the repo's and the site template's TypeScript, Vite and Vitest configs map to the module's `public.ts` (decision 0057). Nothing else of another module resolves.
- Everything else goes through kernel events.

**Errors.** One shape: RFC 9457 problem details (`application/problem+json`) with `type`, `title`, `status` and `detail`, plus a stable `code` such as `blog.post_not_found`. `type` is `urn:mechframe:problem:<code>`, the same on every site. Field errors go in an `errors` map.

**Inputs and outputs**

- Every body is a Pydantic model in strict mode; no raw dicts.
- Every answer is a model too: an `Answer` (`kernel.answers`), named as the route's `response_model`, which refuses keys it doesn't name. A route that sets a cookie or header builds its JSON with `answer(Model, content)`; a 204 has no body. `tests/test_openapi.py` fails a route that declares no answer (decision 0042).
- Lists use cursor pagination (`?cursor=&limit=`, at most 100) and return `{items, next_cursor}`.
- Ids are UUIDs. Times are `timestamptz` in UTC. Money is integer minor units plus an ISO 4217 currency code.

**Work and I/O**

- Async end to end. Blocking calls go through `run_in_threadpool`.
- Anything slower than about 1 second goes to `jobs`, never into the request.
- Outbound HTTP uses httpx with timeouts. An address a person typed is asked through the kernel's SSRF guard, `outside.client()` (section 6, decision 0150), never through a client of the module's own.

**Settings.** A module declares a Pydantic model, `Settings` in `schemas.py`, with a default for every field. The kernel stores it with version history and save-conflict checks (the VybeSite pattern). A field typed `SecretStr` (or `SecretStr | None`) is a secret: sealed at rest with `ENCRYPTION_KEYS` (MultiFernet, newest key first), never shown, never kept in a version. A secret anywhere else, such as in a list, a nested model or as `SecretBytes`, is refused when the module registers (decision 0009). A field another route must check before it's saved (the AI's model, against Anthropic's list) is registered as its own route's: `settings.register(id, model, own_route={field: sentence})`. The settings form's save then refuses a change to it with 422 and that sentence, and only a save with another `via` makes one (decision 0064). A module does the same by giving `schemas.py`'s `OWN_ROUTE`, `{field: sentence}`, for the fields only its own routes save, as payments' key, checked with Stripe after a recent sign-in, is (decision 0086).

**Logs.** Structured JSON, never secrets, tokens or full email addresses.

**Hooks every module can fill.** A hook is a point every module fills the same way, so a shared module can work across all of them without importing any (decision 0018). Each is optional: a module that doesn't take part declares nothing and loses nothing (decision 0052, `dev plans/contracts/hooks.md`).

| Hook | Shape | Defined in |
| --- | --- | --- |
| Content lifecycle | module.json's `content_types[].lifecycle`; `lifecycle.py`'s `PUBLISHABLE`, models subclassing `lifecycle.Publishable`; the kernel's `kernel.publish_due` job; the events `kernel.content.published` and `kernel.content.unpublished` | 5, 6, 7, 10, 11 |
| Taxonomy | module.json's `vocabularies` and `content_types[].taxonomy`; `kernel.taxonomy`'s `tag`, `terms_for`, `tagged` and `untag_all`; the tables `kernel_vocabulary`, `kernel_term` and `kernel_term_link`; `GET /api/kernel/terms` and the admin's term routes under `kernel.taxonomy.manage` | 5, 6, 7, 10 |
| Search index | module.json's `content_types[].search`; `search.py`'s `SEARCH`, a `search.Source` for each searched type; `kernel.search`'s `index` and `remove`; the table `kernel_search_document`; the kernel's listeners to `kernel.content.*` and its `kernel.search_reindex` job; `GET /api/kernel/search` | 5, 6, 7, 10 |
| Bot check | a public form's `bot: kernel.BotProof`; `bot.verify(request, proof, form=, db=)` answering `Pass()` or `Held(reason)`, a held submission kept and set apart, never dropped; the settings section `kernel.bot` naming the provider (`form`, or a module's `__init__.py` `BOT_PROVIDER`); the kit's `<BotFields />` and `useBotProof()` | 6, 7, 8 |
| Seed data | `seed.py`'s `seed(db, ctx)`, idempotent; `seed.Context`; `kernel.seed.run`; the site's `python -m app.seed` (its own `app/site/seed.py` last), the harness's `python -m harness.seed` and `mechframe seed`, each refused unless `MECHFRAME_ALLOW_SEED=1` | 4, 6, 7, 12 |
| Consent categories | each `CSP` entry's third item, `necessary` (the default), `analytics`, `marketing` or `media`; `GET /api/kernel/site`'s `consent: {mode, categories}`; CONSENT_MODE (`ask` or `off`); the web's `useConsent(category)` and `<ConsentGate>`, the choice in the cookie `__Host-mf_consent`; the CSP unchanged | 6, 7, 8, 9, 15 |
| Export and erase | module.json's `data_hooks`; `privacy.py`'s `export_user_data(db, subject)` and `delete_user_data(db, subject)`, `privacy.Subject` `{user_id, email}`; `privacy.export` and `erase`; 14.7's export: `POST /api/auth/account/export`, the job `kernel.privacy_export`, `GET /api/auth/account/exports/{id}`, the table `kernel_export` | 5, 6, 7, 10, 14.7, 14.11 |
| Dashboard cards | `dashboard.py`'s `ATTENTION`, `async (db, user) -> list[attention.Item]`, each item naming its permission, and `SETUP`, a tuple of `setup.Step`; `GET /api/kernel/admin/attention` with the modules' items; `GET /api/kernel/admin/setup`; the Dashboard's Set up card | 6, 7, 8 |
| Entitlements | module.json's `grants`; `entitlements.py`'s `GRANTS`, an `entitlements.Source` for each kind of thing a module opens for a person (`grant(db, subject, resource_id)`, `offers`, answering `Grant` and `Offer`); `kernel.require_access(kind, param=, permission=)` on a route and `entitlements.check`, `granted` and `subject_of` in code; owners and the named permission's holders pass, the first grant of the modules on wins, deny by default; `GET /api/kernel/access?kind=&id=`; the web's `useAccess`; no table, no migration and no permission of the kernel's (decision 0052) | 5, 6, 7, 8, 14.8 |
| Item references | `refs.py`'s `REFS`, a `refs.Source` for each type of thing another module may point at (`find` and `pick`, answering `refs.Ref`, which may carry a `caution` to show with the thing and when it last `changed`, decision 0125); `kernel.refs`'s `types`, `find` and `pick` for the modules on, `refs.UnknownType` for any other type; `refs.py`'s `USES`, a `refs.Pointer` for where a module that points places things, read through `refs.uses` (decision 0081), a save pinning what it stores (`find(..., pin=True)`) and a delete reading `uses(..., deleting=True)`, so neither races the other (decision 0092); the web's `refs.upload`, offers to make a thing of the module's own type from a file, drawn by a module that points (decision 0081); `refs.py`'s `PAGES`, a `refs.Pages` for the page a module shows for an account, read through `refs.pages` (decision 0090); no table and no route of the kernel's | 6, 7, 8 |
| Site options | `__init__.py`'s `SITE_OPTIONS`, the type a module takes; the site's `backend/app/site/options.py`'s `OPTIONS`, by module id, given to `create_app(options=)`, `create_worker(options=)`, the seed and the owner's link; `kernel.site_options(id)`, the value or None; the start refusing an id that isn't installed, a module that takes none and a value that isn't its type; no table and no route of the kernel's (decision 0082) | 4, 6, 7 |
| Recovery | `recovery.py`'s `async def settle(db, copied_at) -> Sequence[str] \| None`, for a module that would do something twice or wrongly on a database put back from a copy (a send still scheduled, a hold that has ended): it makes that safe in the caller's transaction, never commits, and may answer plain sentences, with no name or address in them, for whoever is restoring; `kernel.recovery.settle(db, copied_at, erased=)` runs the kernel's own part, then every installed module's, on or off, in id order, and audits `kernel.recovery.settled`; the start refusing a `settle` that isn't `async def`; no table, route or permission of the kernel's (decision 0126) | 6, 7 |
| Mail watch | `mail.py`'s `WATCH`, an `email.Watch` with any of `queued(db, message)`, `ended(db, message, ended)`, `skipped(db, kind, to, reason)` and `outcome(db, message_id, state)`, told while its module is on: an address, a kind, times, tries and a reason from `email.REASONS`, never a subject, a word, a link or a provider's own text. `queued`, `skipped` and `outcome` run in a savepoint of the caller's transaction, `ended` in one of its own after the send's outcome is written, so nothing a watch does stops an email, repeats one or undoes the caller's change; an error in one is logged by its type and dropped. The sending side fills `kind=`, `Template(label=, lasts=)`, `EMAIL_SKIPS` with `email.skipped`, `EMAIL_CHECKS` (decision 0159), and `email.outcome`; no table, route or permission of the kernel's (decision 0128) | 6, 7 |
| Versions and trash | module.json's `content_types[].revisions`; `revisions.py`'s `REVISIONS`, a `revisions.Source` for each such type: its `label`, the permissions `edit` and `delete` (and `edit_own` and `delete_own` for a thing that's somebody's own), its editor's `link`, its fields' `labels`, `people`, those of its fields that hold an account's id, and `fields(db, id)`, `words(db, values)`, `put_back(db, id, values, version=, by=)`, `make_again(db, id, fields, by=)` and `let_go(db, id, fields)`, the last run with the module off too; `kernel.revisions`' `before`, `keep`, `trash`, `trashed` and `forget`; the tables `kernel_revision` and `kernel_trash` and the daily job `kernel.empty_trash`; `GET /api/kernel/admin/revisions` with a version's own page and its restore, and `/api/kernel/admin/trash` with its kinds, restore and delete forever, each by the module's own permissions and none of the kernel's; the page `/admin/trash`; the web's `<History>` and `useTrashNote()`; the start refusing a type listed with no source and a source not listed, a type that isn't the module's own, and a permission its manifest doesn't declare (decision 0134) | 5, 6, 7, 8, 10 |
| Proof of a sale | `proof.py`'s `PROOF`, `async def (db, purpose) -> proof.Proof \| None`, for a module that sells, delivers or records something about a sale another module may have to prove: only what it recorded and when, never more (a link that was given isn't a file that was downloaded), None for a purpose it doesn't know, whose sale it is in `buyer`, and nothing of an erased buyer; `kernel.proof.about(db, purpose)`, asked of the modules on, one that fails left out and named; the start refusing a `PROOF` that isn't `async def`; no table, route or permission of the kernel's (decision 0153) | 6, 7 |
| Where an old address went | `server_copy.py`'s `MOVED`, a `server_copy.Finder`: asked in the modules' order, only while its module is on and only once no page, file or address of the kernel's answers, so it can't hide one; one that fails is logged and the address stays a 404, a database that's down is a 503; a move it gives is a 301 that browsers keep for an hour; the app asks the site once about a link to an address it has no page for; the start refusing a `MOVED` that isn't a `Finder` (decision 0154) | 6, 7, 9 |
| A file a module makes | module.json's `routes.files`; `server_copy.py`'s `MADE_FILES`, a `server_copy.Files`, whose `file` answers those addresses and whose `alternates` every public page's head names; with the module off, the address is whoever else's it is; one that fails names none and leaves the page; the start refusing one without the other, a first segment that isn't fixed, and an address a page has (decision 0161) | 5, 6, 7, 9 |

## 8. Frontend rules and UI slots

A module's web binding registers its routes and slots through one `defineModule` call, styles itself only with theme tokens, and holds no business logic. That last rule is what lets desktop and mobile bindings reuse the same API later.

```ts
// modules/blog/web/module.web.ts
export default defineModule({
  id: "blog",
  routes: {
    public: [{ path: "/blog", lazy: () => import("./pages/BlogIndex") }],
    admin: [{ path: "/admin/blog", lazy: () => import("./pages/BlogAdmin"), permission: "blog.post.write" }],
  },
  slots: {
    "nav.public": [{ label: "Blog", to: "/blog" }],
    "admin.dashboard.widget": [{ lazy: () => import("./widgets/DraftsWidget") }],
  },
});
```

| Slot | What a module adds there |
| --- | --- |
| `nav.public` | A link in the header's menu |
| `nav.member` | A link in the member area |
| `nav.admin` | An admin sidebar entry |
| `nav.footer` | A link in the footer's menu (decision 0056) |
| `admin.dashboard.widget` | A dashboard card: scannable, one line of status, a link to the detail |
| `admin.settings.section` | A section on the admin Settings page |
| `account.section` | A section on the member's account page; a site leaves a module's off with `defineSite`'s `leaveOff` (decision 0093) |
| `site.footer` | Footer content |
| `editor.tools` | A button in every `MarkdownEditor`, after its own and the page's `tools` (decision 0060) |
| `prose.embed` | A player for the links it claims, where `Prose` draws one alone in its paragraph (decision 0060) |
| `content.share` | A card for sharing what a module's admin page is about, where that page draws `ShareParts` (decision 0067) |
| `content.reactions` | The row of reactions under a thing on a module's public page, where that page draws `ReactionParts` (decision 0068) |
| `content.comments` | The comments under a thing on a module's public page, where that page draws `CommentParts` (decision 0069) |
| `site.tools` | A tool staff use on the site's own pages, over every public and member page, for those who hold its permission (decision 0160) |
| `refs.upload` | An offer to make a thing of the module's own type from a file, which a module that points draws where it adds that type, such as featured's picker (decision 0081) |

The slots are typed (`Slots`): links take `{label, to, permission?}`, `permission` a key or `{ anyOf: [...] }` of two or more different keys (decision 0097), with `section` and `icon` for `nav.admin`; the rest take a part that loads (`lazy`). The two text slots' parts are given props, and the kit draws them, never a `SlotOutlet` (decision 0060). `editor.tools` takes `{id, lazy, permission?}`, its part given `{editor}` (`wrap`, `insert`, `selected`). The kernel's own entries come before the modules'. `prose.embed` takes `{claims(href), lazy}`, its part given `{href, words}` in place of the paragraph. `content.share` takes `{id, lazy, permission?}`, its part given `{type, id, live, adminPath}`: a module's admin page draws `<ShareParts type id live />` for its content, each part in its own error boundary, and nothing while no module on fills it, so the page never imports the module that does (decision 0067). `content.reactions` takes `{id, lazy}`, its part given `{type, id}`, the thing as item references name it (hook 11): a module's public page draws `<ReactionParts type id />` under its thing, in the same way (decision 0068); `keys` draws only those reactions of the palette and `small` the smaller pill, as a comment's heart is (decision 0069). `content.comments` takes `{id, lazy}`, its part given `{type, id}`: a module's public page draws `<CommentParts type id />` after its thing, in the same way (decision 0069). `shop.order.actions` takes `{id, lazy, permission?}`, its part given `{orderId, number, status, delivers}`, `delivers` the order's things as item references name them: shop's order panel draws `<OrderActionParts orderId number status delivers />` for a paid order with nothing to ship, in the same way, so a module that delivers (downloads) adds its own action (decision 0089). `auth.sign_up` takes `{id, lazy}`, its part given `{news, onNews}`: the kernel's Create an account draws it under the password with `<SignUpParts />`, in the same way, so the module that keeps the site's news list (campaigns) adds its box, never ticked for anyone (decision 0104). `site.tools` takes `{id, lazy, permission}`, the permission required: the site frame draws each part itself, at the end of the body, over every public and member page, whatever header and footer the site gives, and the start refuses an entry that names none. Nothing of it is loaded for anyone who doesn't hold the permission, and the sign-in and admin frames draw none. The part places itself, MUST leave the page as it was, and one that fails is left out (decision 0160). `refs.upload` takes `{type, label, hint, into, accept, multiple, permission, lazy}`, read with `useSlot` and drawn by the module that points, never a `SlotOutlet` (decision 0081): `type` is the module's own `<id>.<name>`, `permission` the one its upload needs, and `lazy` loads a `RefUploader`, `upload(file, sent, signal, waiting?)` answering the thing made, `{id, title}`, through the module's own routes, `waiting` told true while something waits to be sent again, its connection dropped or quiet, or its answer one that `sendFile` tries again (408, 429, a 5xx, or a part's 403, whose link may have run out), and false once it moves (decision 0115), and `readiness(id, signal)`, if given, answering `{percent, words, failed}` until it's ready, then null. A part that fails is left out, and its link drawn again. `mountApp` hands both to the kit through `TextPartsContext`, so the kit reads no slot itself. A link slot's entries may also be loaded from the module's own API, `defineModule({ links: { "nav.public": load } })`, for a menu its people choose (decision 0056): each loader runs through TanStack Query while its module is on, read again on a new page once a minute old, its links after the module's fixed ones, a link that isn't a path on this site, or whose permission isn't a key or such an `anyOf`, left out with a warning, a failed load leaving the rest. `useSlot` gives only the entries of modules that are on and that the person may see, and `SlotOutlet` draws each part in its own error boundary. The frame's header draws `nav.public`, its footer `nav.footer` and then `site.footer`.

**The shell** (`mountApp`, mounted with `createRoot`) is a data router. The kernel's sign-in pages and the landings from mail sit in a frame of their own, with no site menus (decision 0043); public and member pages sit in the site frame, a module's while it's on, but for a public route with `whileOff: true`, a person's way out of the site's emails (decision 0159); member pages behind `RequireAuth`, which sends a signed-out person to `/sign-in?next=<path>` (only ever a path on this site); admin pages in the admin frame behind `RequireAdmin` (a member gets the 404 page, staff without a second factor go to `/account?needs=second-factor`), and each one that names a permission behind it too (`RequirePermission` shows the no-access page, never a redirect). An admin route names one permission, or `{ anyOf: [...] }` of two or more different keys for a page whose sections each need their own, which opens for a holder of any of them; the start refuses any other, a fixed link's too. A page that names `anyOf` MUST draw each section, and each control, only for the holders of the permission its routes ask, since opening it grants nothing (decision 0097); the Dashboard needs only `RequireAdmin`. The router holds only the modules on, read once at the start, and matches with case as the server does, so an address goes to the module on that the server would give it; a module switched off while the app is open becomes the 404 page, before any sign-in or permission is asked for, once the app reads the switches again (on the next page opened, or the window's next focus, once they're five minutes old). The kernel's own pages (sign-in, sign-up, the email landings, the account's and the admin's) are one list, `kernel.json`'s `pages`, which the router and the server each keep in code, held to it by tests. A module route that takes one under its first segment (`/account/:tab`) is refused at the start; one that starts with a `:name` (`/:slug`) may meet them and never gets them. A write refused for a step-up opens one dialog for every write refused with it, and is sent again once the person has confirmed it's them (decision 0043). A module's component tests draw its parts with `renderWithKernel` from `@/kernel/testing`. A module's public page whose content isn't there, a draft or an address it doesn't have, draws the kernel's `NotFound`, the same 404 page the server's copy answers for it.

**The site's own pages** are `defineSite({ routes: { public, member }, slots })` in `src/site/site.ts`, given to `mountApp({ modules, site })` (decision 0048). They sit in the site frame as a module's do, member pages behind `RequireAuth`, but they're always on: no switch on Features, and nothing waits for one. Their routes come first, so a site's route wins a tie with a module's; a module's more specific route still wins. The site has no admin pages, and its slot entries show whatever modules are on. `site` is the kernel's id for them, which no module may take.

**The site's own header and footer** are `defineSite({ ..., header, footer })`, two components (decision 0048, amended; `dev plans/contracts/site-frame.md`). The site frame draws them in place of its own on every public and member page, the kernel's home, account pages and 404 pages included, after its skip link and around its `<main>`; the sign-in and admin frames keep theirs. The site's header draws its own `<header>` and the footer its own `<footer>`, so either can be sticky; it builds the header from `SiteAccountLinks` (Sign in, or the member's links, Your account, Admin for staff and Sign out), `SlotOutlet` and `useSite`, and puts `nav.public`, `nav.footer` and `site.footer` where they belong, or the modules' entries there don't show. One that fails to draw is replaced by the frame's own, and the page stays. A public or member route marked `bleed: true`, a module's or the site's, runs edge to edge: the frame's `<main>` drops its padding while it's open, set as the route matches, inside the module's switch; an admin route can't be bleed. A page draws a part after the site frame's footer with `<AfterFooter>` (`dev plans/contracts/after-footer.md`), such as a player docked at the window's foot: a portal to a holder the frame draws last in `.mf-site`, with no box of its own, so a sticky bar sticks over the whole page and settles below the footer. It goes when its page closes, draws nothing in the sign-in or admin frames, and brings its own landmark, being outside `<main>`. While the frame's `<main>` is empty (a page's code on its way, the module switches still being read) or holds only the session guard's empty busy mark, nothing after it is drawn, the footer and the part after it included, so the page and the footer arrive together and a first load never moves the footer (decision 0066, `dev plans/contracts/footer-shift.md`).

**A module's account card the site draws itself** is left off with `defineSite({ ..., leaveOff: { "account.section": ["downloads"] } })` (decision 0093): the site draws that module's account page on its own, from the module's `public.ts`, and the Account page drops the module's `account.section` entries. The module's other slots stay. `account.section` is the one slot it takes; an id that isn't a module id, or another slot, is refused as `defineSite` is checked, and a module named that draws no account card is warned of in the console, not refused, since it may have been removed since.

**The site's own account pages** join the account's pills with `defineSite({ ..., accountPages: [{ to: "/account/downloads", label: "Downloads" }] })` (decision 0098): after the kernel's four (Profile, Sign-in and security, Notifications, Activity), in the site's order, each marked current only on its own page (matched case by case, as the router does). Each is one of the site's own member routes under `/account/`, a plain path at a fixed address; another address, one of the kernel's, or one given twice is refused as `defineSite` is checked.

**The site's own parts of the sign-in pages** are `defineSite({ ..., signIn: { mark, art, signUp, copyright } })` (decision 0103), each the kernel's own where the site gives none: `mark`, a component drawn in a 36px box beside the site's name, in place of Settings' logo; `art: { src, words? }`, a picture drawn round at up to 520px beside the form on a wide window, with a line under it, in place of the same logo; `signUp: { title, lead }`, Create an account's heading and lead; and `copyright`, the footer's words after the © and the year, in place of the site's name. The forms, their sizes and the phone layout stay the kernel's. `art.src` is an imported picture, a path on this site or an `https:` address; another address, empty words, or a `mark` that isn't a component is refused as `defineSite` is checked. A mark that fails to draw is left out, and the page stays.

**Rules**

- Styling comes only from tokens (`var(--mf-*)`; `themes/README.md` lists the kernel's required ones). A site names its theme on `<html data-theme="...">`, or two of them, below. Hard-coded colors fail the checks (ESLint for TypeScript, `tests/test_themes.py` for CSS). Tailwind v4's theme maps to the same tokens.
- **Light and dark** (decision 0148). A site MAY offer both by naming a light theme and a dark one beside its own, `<html data-theme="..." data-theme-light="..." data-theme-dark="...">`; `data-theme` MUST be one of the two, and is what a reader without scripts gets. One name without the other refuses to start. What shows is what the visitor chose, else what their device asks for. The choice is one word in the browser's `localStorage` (`mf-color-scheme`), never sent, and goes to every open tab. The server writes one script into such a site's head, so the right theme is on before anything is painted (section 15). The kernel's header, sign-in pages and admin draw the button; a header of the site's own draws `<ColorSchemeButton />`. A site that names one theme gets no script, no button and the same bytes as before. A part that needs a rule for dark alone goes by the theme that shows (`themes/README.md`), never by `prefers-color-scheme`.
- A date a person reads is in US order, "December 14, 2026" or "Dec 14, 2026", on every page, in every mail and in every answer, never in the order their browser writes dates (decision 0107): `toLocaleDateString("en-US", ...)`, the kit's `Day` and `TimeAgo`, and on the server `f"{day:%B} {day.day}, {day.year}"`. ESLint refuses a date formatted with no locale named, and `tests/test_us_dates.py` one written with the day first.
- A public form (contact, a sign-up for news, a review) draws the kit's `<BotFields />`, sends `bot: useBotProof().proof()` with its values, and thanks a sender the same whether the server passed or held the submission, so a bot learns nothing (hook 5, decision 0052). Its module calls `bot.verify` before it stores anything, keeps a held submission set apart with its reason, and never drops one.
- What a page loads from a host its module's `CSP` puts in a consent category (an analytics script, a video player, an ad pixel) sits inside `<ConsentGate category>` and loads only once the category is granted (hook 6, decision 0052). An embed's facade click is the consent to `media`: its `fallback(grant)` calls `grant`. Analytics and marketing wait for a banner, which is the `consent` module's. The choice lives only in the browser, in the first-party cookie `__Host-mf_consent` (the granted categories joined by dots, 180 days, set by script), and a module keeps no consent record of its own.
- Use the kernel UI kit before writing a new component. Someone's Markdown is written in its `MarkdownEditor` (Write and Preview, the module's own buttons in `tools`) and drawn with `Prose` from the HTML the server made; search and sharing words are `SearchFields` (decision 0055). The admin shell is built to the Vibrant Mindz canvas Admin design, styled by theme tokens, for every site, with VybeSite's behavior (accordions, unsaved changes, save conflicts, section history) and not its looks; only its generic parts are the kernel's (decision 0040).
- Data comes only through the generated client and TanStack Query; no `fetch` inside components.
- Every route is lazy-loaded, so a module that is switched off costs nothing in the bundle a visitor downloads.
- Forms guard unsaved changes and send a `version` for optimistic concurrency (VybeSite's SaveConflict).
- An editor of a type whose versions are kept draws `<History>` in its bar, its delete dialog says the thing goes to Trash for 30 days, and the delete answers with `useTrashNote()`'s note (hook 15, decision 0134). An editor of any other type goes on saying its delete is final.
- Accessibility: WCAG 2.2 AA, full keyboard use, focus moved on route change (VybeSite's RouteFocus).
- Admin screens follow the owner's lens: say what's wrong, why it matters and what to do; detail one click deeper in an accordion; a dashboard you can scan at a glance.
- **The admin's frame** (decision 0044): the sidebar's sections, each one link to its first page the person may open, its pages under it while one is open; the top bar's breadcrumb, Search or jump to (Ctrl K or ⌘ K, the pages the person can see), the person's notices and View site; under 960px the sidebar behind Menu. The Dashboard lists "Needs you" from `GET /api/kernel/admin/attention`, the kernel's items and the modules' (`dashboard.py`'s `ATTENTION`), each item only for those who hold its permission, the worst first; then a Set up card while any of the modules' setup steps (`dashboard.py`'s `SETUP`, `GET /api/kernel/admin/setup`) is open, each checked as it's read, the done ones ticked; then the modules' `admin.dashboard.widget` cards (a `StatCard` each, most often). A module whose `ATTENTION` fails loses its items, logged, and a step whose check fails shows open: neither breaks the Dashboard (hook 8, decision 0052).

## 9. Public rendering, SEO and AI crawlers

Every public page MUST be readable without JavaScript, because GPTBot, ClaudeBot and PerplexityBot fetch pages but don't run their scripts; only Google's and Apple's crawlers render JS ([Vercel, Dec 2024](https://vercel.com/blog/the-rise-of-the-ai-crawler)). Python can't render React on the server, so MechFrame uses VybeSite's server-copy pattern.

**What the server sends for each public URL** (VybeSite `site_routes.py` and `site_html.py`)

1. The page's own head tags: title, description, an absolute canonical, Open Graph and Twitter tags.
2. The page's words as plain semantic HTML inside the app's root, which React replaces on its first render.
3. Structured data (JSON-LD): Organization or LocalBusiness on the home page, BlogPosting for a post, FAQPage where a page has questions.
4. A real 404 for an address the site doesn't have, never a 200 shell.

**What a module with public routes provides** in `server_copy.py`: `PAGES`, a `server_copy.Pages` (decision 0041, replacing the four functions first written here).

**Parts of another module's page** (decision 0069): a page whose `Page.thing` names what it's about, `(type, id)` as item references do, takes the words that modules on add about that thing, each module's `server_copy.py` `PARTS`, a `server_copy.Part`, after the page's own. Comments adds a post's newest 50 approved comments and their replies this way, so crawlers read them with the post and neither module imports the other. Each part is read in a savepoint: one that fails is logged and left out.

| Method | Returns |
| --- | --- |
| `page(db, path, params)` | For an address one of its `routes.public` patterns matched, with the pattern's `:name` parts: a `Page` (title, description, words, JSON-LD, image, Open Graph kind, published and modified times, noindex, the canonical's query), a `Moved` (a 301 or 302 to a path on this site), or None for a 404. One call reads the rows once |
| `sitemap(db)` | Every public page as an `Entry` (path, last modified, and with a title, a link in `llms.txt`; `noindex` keeps it out of both) |

**A picture made for a page** (decision 0149): a page is shared with its own picture; with none, with the one a module on made for it (its `server_copy.py`'s `PICTURES`); with neither, with the site's social card. Only pages open to anyone are asked for, in a savepoint, so a failure leaves the card. A made one carries its size (`og:image:width` and `height`) and `data-made`, by which `<Seo>` leaves it in place on the first page and drops it on the next.

**An address the site doesn't have** (decision 0154): once nothing answers, each module on with a `MOVED` is asked where it went (hook 17), before the 404. The move is a 301 with `Cache-Control: max-age=3600`, so one written wrong can be put right. In the app, a link to an address with no page asks the site once, by HEAD, and follows if it moved. **The names a site used to have,** `OLD_SITE_HOSTS`, go to the same address at `SITE_URL`, as `www.` does, but for a webhook's, which nobody forwards. The start refuses one that isn't a name alone, or is the site's own.

**A file a module makes** (hook 19, decision 0161), such as a feed, is sent as its own type, never in the app's shell, with an `ETag` and `Cache-Control: no-cache`: a reader that says it has the same one (`If-None-Match`) gets a 304 with nothing in it. It's never in `sitemap.xml` or `llms.txt`. Every public page's head names the site's feeds, by which a reader given any page's address finds them. In the app, a link to one leaves for it, since no page of the app's is there.

**Reading the site from inside it** (decision 0149): `server_copy.read(db, path)` answers through the code the shell answers with, so a module that looks at the site's pages sees what a visitor is sent, and asks nobody over the network.

**The site's own pages** are `create_app(site=server_copy.SitePages(public=..., member=..., pages=...))`, from its `backend/app/site/pages.py` (decision 0048). They're checked as a module's and answer the same way, always on, and listed in `sitemap.xml` and `llms.txt`. At the same rank a site's pattern takes an address from a module's, and the start logs it; a module's more fixed pattern still wins.

The words come from the kernel's builders (`h1`, `h2`, `h3`, `p`, `ul`, `link`, `time`, `section`, `article`), which escape every value: one `h1`, `h2` per section, no inline styles. An `h2` or `h3` may name its place in the page (`h2("Hours", id="hours")`), so a link to it lands there with no scripts (decision 0146). `cleaned` passes HTML made elsewhere, such as a post's Markdown, through nh3, and the finished words are cleaned again against a tight allowlist. The start refuses a module with `routes.public` and no `PAGES`, or the reverse, and two patterns that answer the same address at the same rank: the one with more fixed segments wins.

**What the kernel answers** at an address outside the API: a module's page in the app's shell (`WEB_DIST`'s `index.html`, between its `page-head` and `page-body` markers, or a minimal shell while it's unset); a file of the built app, only ever from inside its folder, `/assets` immutable; a 301 for a trailing slash; the shell with noindex, titled "{title} · {name}", for each of the kernel's own pages, whatever module pattern also matches it; the shell with noindex for a member page and the rest of the admin; a 404 with the shell and noindex for anything else or a module that's off, but for the pages in its `routes.while_off` (decision 0159); a 503 with `Retry-After` for a page whose rows can't be read. `/` is the kernel's home page (the site's name, description and Organization JSON-LD) until a module on declares it. HEAD is answered as GET.

**The words and the app.** A reader without scripts sees the words at once. In a browser that runs scripts, `@media (scripting: enabled)` hides them until React's first render replaces them, and a delayed animation shows them after 3 s in case the app never arrives: CSS alone, so no timer and no change to the CSP. `GET /api/kernel/site` gives the web app the site's name and identity (not `llms.txt`'s summary or the crawlers' switch) and what it asks consent for (section 8), and `<Seo>` keeps the head tags current in place as the person moves between pages, dropping the first page's JSON-LD once they've left it.

**The site's identity** is the settings section `kernel.site`: its description, kind (`Organization`, `LocalBusiness`, `MusicGroup`, `Person`), logo, social card (every page's image unless it has its own), profiles, the summary for `llms.txt` and the AI crawlers' switch. The name stays `SITE_NAME`.

**Kernel-owned files**, generated per request from the modules on: `sitemap.xml` (50,000 addresses at most), `robots.txt` (every crawler welcome but in `/admin` and `/api/`; member pages are `noindex` in their shell instead; the AI crawlers named in a group of their own, allowed by default and turned away while the site refuses them) and `llms.txt` (llmstxt.org, 500 links at most).

**The known cost: two renderers.** The server copy and the React page describe the same content, so they can drift apart. Both MUST read the same rows. From K4's first React page, a Playwright test (`kernel/tests/e2e/parity.spec.ts`) checks that every visible heading and paragraph on the rendered page also appears in the server copy. A TypeScript port would remove this cost (section 19).

## 10. Data rules and migrations

Each module owns its own tables and its own migration branch. It links only to the kernel's tables, never to another module's.

**Naming and ownership**

- One Postgres database per site.
- Tables are named `<module_id>_<name>` (hyphens become underscores). Kernel tables use `auth_` and `kernel_`.
- A module MAY have foreign keys to its own tables and to `auth_user`. It MUST NOT have foreign keys into another module's tables. It stores the id, and listens for the other module's delete event.

**Migrations**

- Each module's migrations form their own Alembic branch, labeled with the module id and depending on the kernel's branch.
- Every migration MUST downgrade cleanly. CI runs upgrade, downgrade, upgrade on an empty database and on seeded data.
- A migration that drops or rewrites data is marked `destructive = True` in its file. Once its branch is in the database, `python -m app.migrations upgrade` stops before anything runs and names it, until the owner names it back with `--confirm-destructive <revision>`: a deploy's pre-deploy step fails there, and the owner runs it by hand after a backup. On a database new to its branch (a new site, a module just added) it runs unasked, since the tables it could touch are made in the same upgrade (decision 0049).
- Any other migration MUST leave the version before it working on the new tables (decision 0130). A host that goes back to the last version puts its code back, never its database, so nothing that code reads or writes may be gone, renamed, of another type or newly required. Add beside what's there, and take the old away in a later version, marked `destructive`. `tests/test_migrations_only_add.py` holds each migration to it.
- A site that went back to the version before has a database ahead of its code. `backend/migrations/ahead.json`, `{"revisions": [...]}`, then names every revision of the version that was put back: while the database holds none but those, and the version there now has none that isn't named, `python -m app.migrations upgrade` runs nothing and exits 0. Without the file, a revision the code has no file for is refused and named, and nothing runs (decision 0131).
- Removing a module keeps its tables unless the owner runs `mechframe remove <id> --drop-data`.

**Personal data**

- Any module whose tables reference a user, or that keeps a person's address, MUST give `privacy.py`'s `export_user_data(db, subject)` and `delete_user_data(db, subject)` and say so in `data_hooks` (hook 7, decision 0052). `subject` is `privacy.Subject`, `{user_id, email}`, so what was sent by address is found too. An export answers lists of JSON objects by name; a deletion removes or anonymises the rows in the caller's transaction and never commits. The kernel calls them for account export and account deletion (section 14), every installed module's whether it's on or off.
- Logs, events and other records that grow MUST declare a retention period. The kernel's retention job enforces it (VybeSite `retention_service.py`).

**Versions and trash** (hook 15, decision 0134). For a type whose module.json entry says `revisions: true`:

- Every save that changes the thing's words MUST lock its row, then call `revisions.before`, change it, and call `revisions.keep`; every delete MUST lock it and call `revisions.trash` before its rows go, all in the one transaction. An address that moves, a publish and a scheduled publish are saves of nothing: `keep` finds no change and keeps nothing.
- A version is the thing as a save left it, in `kernel_revision`: its title, its fields as JSON by its source's `labels`, whether the site showed it, who saved it and when. The newest 50 of each thing are kept, one person's saves within 10 minutes of the first are one version, and one over 1 MiB keeps its day and its person alone.
- `fields` MUST NOT put in `values` what bringing a version back must not change: a sign-off, a published state, a stock count, a price another company holds, a secret or an address. What `make_again` needs of those, such as the day it first went live, goes in `aside`, which only the trash keeps.
- `put_back` MUST save through the module's own service, with its checks and its 409. `make_again` MUST make the thing a draft under its old id, at the next free address if its own was taken; one that has no draft of its own goes back into what it was part of, a song on its album, and the note says so when the site shows it. Each names what couldn't come (`Restored.left_out`): a picture deleted meanwhile, a term that's gone.
- `kernel_trash` holds a deleted thing for 30 days, whole, then `kernel.empty_trash` calls its source's `let_go` and lets it go, its versions with it. What a delete can't take back waits for `let_go`: freeing pictures, deleting uploaded files, dropping what others keep about it. A clean-up that looks for things that are gone MUST ask `revisions.trashed` first.
- A version names its person by `auth_user`'s id, null once the account is deleted. A thing that is somebody's own says so (`Fields.owner`), and goes, its versions and its place in the trash, when their account is erased. A field that holds an account's id, such as a post's author, is named in its source's `people`: the kernel shows that person's name, and empties the field everywhere when the account is erased.

**Publishable content** (hook 1, decision 0052). A model that subclasses `lifecycle.Publishable` MUST set `__content_type__` to its `<id>.<entity>` key, the one module.json's `content_types` lists with `lifecycle: true` (the start refuses a model without it). It gets `status` (`draft`, `scheduled` or `published`, a `String(16)`), `publish_at` and `published_at` (timestamptz), the CHECK `ck_<table>_lifecycle` (a known status, a scheduled row's time, a published row's date) and the partial index `ix_<table>_due`. Its migration MUST write the same, with `*lifecycle.columns()` and `*lifecycle.table_args("<table>")`; the start refuses a model whose table lacks the CHECK or the index. Public reads MUST filter with `lifecycle.visible(Model)`, and only `lifecycle`'s functions change the three columns.

**Tagged content** (hook 2, decision 0052). A module tags its content only through `kernel.taxonomy`, from the vocabularies its manifest declares, and never keeps a term table of its own. Terms live in the kernel's `kernel_vocabulary`, `kernel_term` and `kernel_term_link`; a link has no foreign key to the module's row, so a module that deletes a tagged thing MUST call `taxonomy.untag_all` in the same transaction, and MUST hold the thing's row locked while it tags or deletes it, so a tagging can't land after the deletion. A vocabulary whose modules all make it flat shows no parents at once, and its terms lose theirs on its next write. Terms are public, a term made by tagging a draft included, so a term's slug or label MUST NOT carry what the content keeps private. A term with terms under it isn't deleted until they're moved or deleted.

**Search** (hook 3, decision 0052). Postgres full-text search in v1, in the kernel's `kernel_search_document`: a row per public thing, its words (`tsv`, the title weighted A and the body B) kept by Postgres from the title, body and `language`, through a GIN index. A module never keeps a search table of its own, and its documents MUST be public: search finds them without a sign-in, so a source MUST answer None for what isn't public, and the kernel keeps out a lifecycle row that isn't published either way. Content with lifecycle is indexed by the kernel as it's published and unpublished; a module that changes what a published thing shows, or holds content without lifecycle, calls `search.index` or `search.remove` in the same transaction. A document's body is plain text, cut at 100,000 characters. After `SEARCH_LANGUAGE` changes, or once a module is removed, run `kernel.search_reindex`. A module switched off keeps its documents, unfound until it's on again. A search module MAY add a dedicated engine later.

## 11. Events between modules

Modules talk to each other through durable events written in the same database transaction as the change. Handlers run afterward, in the worker, and MUST be safe to run twice.

**Names** are `<module>.<entity>.<past-tense verb>`, such as `auth.user.created`, `blog.post.published` or `payments.subscription.canceled`.

**Payloads** are `events.Payload` models (Pydantic, frozen and strict) declared once, by the module that owns the event, in its `events.py` with `@events.payload(name, v=1)`. Each has a version (`v`, carried beside the payload), holds ids rather than whole objects, and is exported as JSON Schema into `schema/events/` by `python -m tools.event_schemas`. module.json's `events.emits` and `events.listens` list exactly what `events.py` declares and hears, or the start stops.

**Delivery** (decision 0036)

1. `events.emit(db, name, payload)` adds one job per listener inside the caller's transaction: the jobs table (decision 0035) is the outbox, so a delivery exists exactly when the change committed.
2. After commit, the worker runs each delivery: the listener declared with `@events.on(event, "<id>.<name>")`, a job of its own module, which gets the event's id, name, version, time and payload. Every listener and every try sees the same id: a listener MUST be safe to run twice.
3. A failed delivery retries alone, with the jobs' backoff. After 8 failures it is dead: the dead-letter list on the admin System page.
4. A delivery waits while its listener's module is switched off, and runs once the module is back on. A module `MODULES` leaves out gets none.
5. A listener reads the payload into a model of its own or the kernel's (`event.parse`), since modules don't import each other.

**Kernel events every module can listen to**

| Event | When |
| --- | --- |
| `auth.user.created` | An account is created by any method |
| `auth.user.verified` | An email address is confirmed: sign-up's link, a reset that confirms it, an email change's confirmation, an outside sign-in's verified address, or an invite accepted. Version 2, `{user_id, email}`, names the address confirmed (decision 0079) |
| `auth.news.requested` | Someone who asked for the news on Create an account pressed the link of an email that said it signs them up: `{user_id, email, name}`, the address proven, so a listener asks nothing more. A reset, an invite or an email change that confirms the address never emits it (decision 0104) |
| `auth.user.role_changed` | Roles are granted or removed |
| `auth.user.suspended` | Staff suspend an account: it's signed out everywhere |
| `auth.user.restored` | A suspended account is active again |
| `auth.user.deleted` | Deletion completes; modules erase or anonymize that user's data |
| `kernel.module.enabled` / `kernel.module.disabled` | A module is switched on or off |
| `kernel.settings.changed` | A settings section is saved with a change |
| `kernel.content.published` | A module's content went public, now or at its scheduled time: `{type, id}`, the type `<id>.<entity>` (decision 0052) |
| `kernel.content.unpublished` | Published content went back to a draft: `{type, id}` |

The kernel emits `auth.user.created`, `auth.user.verified`, `auth.news.requested`, `auth.user.suspended` and `auth.user.restored` (moderation, decision 0039), `auth.user.deleted` (for the accounts `kernel.remove_unverified` removes and those `kernel.delete_accounts` deletes at their owner's request, decision 0096), `kernel.settings.changed`, `kernel.module.enabled` and `kernel.module.disabled` (the admin's Features page, one for each module whose on-state a switch changed, decision 0046), `auth.user.role_changed` (a grant on the admin's People, with the role ids it added and removed), and `kernel.content.published` and `kernel.content.unpublished` (`kernel.lifecycle`, for every module's publishable content) now: every event above.

An outgoing-webhooks module MAY forward any event to outside URLs, signed with HMAC.

## 12. Module lifecycle

A module is copied in with `mechframe add` (the CLI is `mechframe`, with `mf` as a second name: decision 0034), switched on and off at runtime, and upgraded by comparing against the lock file. Local edits are allowed but always visible.

**`mechframe add <id>`**

1. Bring in each module it requires that the site doesn't have, first and by these same steps (decision 0145). Check `requires` and `conflicts` against the lock file: the kernel's and each required module's version against its range, a conflict declared by either module, and a setting the site sets already. Stop on any of them, writing nothing. A range is `^`, `~`, an exact or partial version, `>=`, `>`, `<=`, `<` or `*`, or several separated by spaces; a pre-release meets it from the lowest pre-release of each lower bound, so the kernel `0.1.0-dev.0` meets `^0.1` (decision 0050).
2. Copy the module's backend, migrations and web folders into the site.
3. Regenerate `backend/app/modules.py` and `web/src/modules.ts`, the two registries the app is built from.
4. Append its env vars to `.env.example`, and to `.railway/railway.ts` as `preserve()` (an apply deletes a variable the file doesn't list: decision 0048), and print the ones still to set.
5. Record its version and every copied file's hash in `mechframe.lock.json`.
6. Print the command for its migrations (`python -m app.migrations upgrade <id>@head`).
7. Print the command for the site's tests.

The CLI runs from a MechFrame checkout, with MechFrame's Python, and copies from that checkout; it fetches nothing, but for `mechframe mcp`, which keeps a checkout of its own (section 17). So the site runs steps 6 and 7 itself, in its own environment (decision 0047). `add` runs whole or not at all: a failure half-way puts every file back.

**The plan first.** `--dry-run` on `new`, `add`, `remove` and `upgrade` makes every check, says what the run would do and writes nothing. `--json` answers a program, a refusal among its answers. The commands they print to run next are the ones for the computer they run on (decision 0145).

**`mechframe new <dir> --recipe <id>`** checks the recipe first (it validates, every module is built, each one's requirements are in it, no two conflict), makes the kernel's site, then runs `add` for each module after those it requires. The theme is the recipe's unless `--theme` is given. The recipe's settings are printed for Admin, Settings (decision 0050).

**`mechframe twin <theme> [--site <dir>]`** gives a site a second theme, so its visitors choose light or dark (section 8, decision 0148); `mechframe twin none` goes back to the one, and `mechframe new --twin <theme>` starts with both. It writes the theme's `tokens.css` as `web/src/theme/twin.css`, its import in `web/src/main.tsx`, both names on `web/index.html`'s `<html>` and the lock's `twin`, all of them or none. It refuses two themes that are both light or both dark (`ext.color-scheme`), a site whose kernel can't offer the choice, and one whose `<html>` doesn't name the lock's theme. `upgrade` treats the twin's file as it does the theme's.

**Switching on and off.** A module is on when the deploy's `MODULES` list allows it and the admin hasn't switched it off on the Features page (VybeSite's parts). While off, its routes answer 404, its slots are hidden, its jobs pause and its event handlers wait; only its ways out of the site's emails stay open (section 7, decision 0159). A switch applies at once in the process that made it and within `MODULES_CACHE_SECONDS` (5 by default) in every other worker (decision 0009).

**`mechframe remove <id>`.** Refuse while another module requires it. Delete its code (its backend package and web folder), registry entries and lock entry, comment out its env vars in `.env.example`, and keep its tables. It also keeps its migrations, since the database's `alembic_version` still names their revision, and its `railway.ts` lines, so an apply keeps what the owner typed into Railway (decision 0050). `--drop-data` waits for the first module with data, since its downgrade must run before its files go (decision 0047).

**`mechframe seed [--site <dir>]`** runs the site's `python -m app.seed` with its `.venv`, as `create-owner` runs `app.owner`: every module's seed data, each after the modules it requires, then the site's own (`backend/app/site/seed.py`), in one transaction (hook 4, decision 0052). A module's `seed` MUST be idempotent, with fixed ids or slugs and a check or an upsert before each write, so a second run leaves the same rows; one that raises keeps nothing. A run is audited each time as `kernel.seed.ran`, and stores its images again, the same bytes, over whatever is at a seed key (`<id>/seed/`). Seed data is for a demo, a review or a screenshot, never a live site: it refuses unless `MECHFRAME_ALLOW_SEED=1` is in the environment, read from there only, never `.env`, and `.railway/railway.ts` never sets it.

**Upgrades**

- **`mechframe upgrade all`** takes the kernel, the template and every module the site has from one commit, in one run, so a module and the kernel build it requires land together. `mechframe upgrade <id>...` takes the modules named, and leaves in what requires them (decision 0129). Each file of a module follows the kernel's rule below, with the hash in the lock as its base. Before anything is written, what the site would end up with is checked as `add` checks it: each module's `requires`, conflicts, and settings no one else sets. A module's new settings are written into `.env.example` and `.railway/railway.ts` and printed.
- An upgrade never goes back to an older copy: the site's database can't.
- **What it touches.** An upgrade ends with what the site's owner should see before it goes live, and `--json` answers the same for a program, in `held`, empty when the update can go by itself. It's held for a file both sides changed, a setting a module can't run without, a migration marked `destructive`, an entry of `updates.json` new to the site that touches anything (section 13), a copy from before there were entries, or a refusal (decision 0130).
- **A site's own nightly update** (decision 0131) is `.github/workflows/update.yml`, off until the repository's variable `MECHFRAME_UPDATES` is `on`. It takes everything from the branch `MECHFRAME_FOLLOWS` names (`released` by default), on a branch of its own; runs every check in the site's `ci.yml` on that commit; copies the database; deploys; and reads the site's pages for five minutes. Well, the commit goes to `main`. If a page that answered before doesn't now, the version before is deployed again. What's held, or went wrong, is said in one issue in the site's repository. The owner's yes is a run of the workflow that names MechFrame's commit, and covers no other; a conflict, a destructive migration or a change to the repository's own workflows is taken by hand, but a document (`.md`) both changed stays the site's (decision 0133). After an update is put back, the next waits for a yes.
- **`released`** (decision 0132) is the branch of MechFrame those sites take from: the commit of `main` that MechFrame's own test site has run well for a day, moved forward each night by `.github/workflows/release.yml` and never back. The test site takes from `main`, and no other site does: following `main` is what makes a site a test site to its nightly update, so one that touches the design or money alone doesn't wait there. A setting does, and so does anything else that's held. A scheduled run there waits until the last update has had its day; one started by hand doesn't. `HEALTH_SHOWS_BUILD=true`, for a test site alone, adds `build` to `GET /api/kernel/health`: the commit in its lock and the seconds it's been up.
- **`mechframe upgrade kernel [--from <ref>] [--base <commit>] [--merged <path>]... [--dry-run]`** is built (decision 0053, `dev plans/contracts/mechframe-upgrade.md`). It reads the new kernel and template from a Git ref of the CLI's checkout, `main` by default, never its working tree. The base is the lock's `kernel.commit`; for an older lock, the commit whose kernel matches the lock's hashes, refused when such commits differ in the template's files until `--base` names one. Each file is compared three ways (the base, the site's, the new copy): a file the site left alone takes the new copy, one only the site changed stays the site's, and where both changed it's a conflict. It runs whole or not at all: with a conflict, nothing in the site changes but a diff for each in `.mechframe/upgrade/`, and the command exits 1; `--merged <path>` keeps the site's merged file. The template's files, the pins and the theme's `tokens.css` follow the same rule, with the site's name and theme written in, but for one thing: these are a site's to edit, so where both changed one in places apart, the site's file takes the new change and keeps its own, and it's a conflict only where the two touch (decision 0133); the site's own folders, the registries, `.env.example` and `.railway/railway.ts` are never compared, and the template's new settings are printed. A template file new in the site's own folders since the base is written where the site has none, named after the run, and the site's from then on. It prints the site's next steps.
- `mechframe check` lists every edited, missing or added file in copied folders, every copy behind the checkout's version, every module whose `requires.kernel` the site's recorded kernel doesn't meet, and every open advisory. It exits 2 when the lock or a copied manifest doesn't validate, 1 on such a module or an open high or critical advisory, and 0 otherwise.

**Customizing without editing.** Prefer settings, slots, event handlers and pages in `site/`. Edit copied files only when those can't do the job.

## 13. Versioning, the lock file and advisories

The kernel, each module and this spec carry their own semver. Because copies don't update themselves, security fixes travel as advisories that `mechframe check` flags in every site.

**The kernel before 1.0.0** is `0.1.0-dev.N` (decision 0102). Each change to the kernel's contract steps N in its own PR (`kernel.json`, `version.py` and `version.ts`, held equal by tests). A module that calls what a build added MUST require it, as `^0.1.0-dev.N`: a range's bound may be a whole version with a pre-release, compared by precedence, so `^0.1.0-dev.1` is `>=0.1.0-dev.1 <0.2.0` and `^0.1` still takes every build. `mechframe add` then refuses the module on an older kernel, and `mechframe check` fails a site that holds one. `tests/test_kernel_requires.py` lists each build's additions and holds every module to them. At the first site's launch the kernel becomes `1.0.0` and modules require `^1.0` (decision 0091).

**What counts as a major version**

- A breaking change to the kernel's public surface or a module's `public.py`.
- A migration that needs a manual step.
- An event payload that changes incompatibly; a new payload version is minor.
- A change to this spec that breaks what a site or a module was built on. One that only adds is minor.

**The spec from v1.0 on** (decision 0091). A PR that changes the contract steps the spec's own number, `1.0` to `1.1` or `2.0`, in this file's title and version line and in `kernel.json`'s `spec`, which the catalog takes; a test holds the three equal. A site's lock keeps the number it has until the site next takes the kernel. Clearer words alone step nothing.

**The lock file**

```json
{
  "mechframe": "0.1.0",
  "spec": "1.0",
  "kernel": {"version": "0.1.0", "files": {"backend/kernel/auth/sessions.py": "sha256:..."}, "commit": "4afc27f..."},
  "modules": {
    "blog": {"version": "0.1.0", "added": "2026-11-20", "files": {"backend/modules/blog/service.py": "sha256:..."}}
  },
  "recipe": "local-business",
  "theme": "machined-light"
}
```

Paths are relative to the site, with `/`. A file's hash is `sha256:` of its bytes with `\r\n` read as `\n`, so the line endings Git writes in a Windows checkout don't read as edits. `recipe` is null for a site with the kernel only. `twin`, optional, is the second theme of a site that offers light and dark (decision 0148). `kernel.commit`, optional, is the MechFrame commit the kernel was copied from: `mechframe new` writes it when every file it copies is as that commit has it, and `mechframe upgrade kernel` always does (decision 0053).

**Advisories.** `ADVISORIES.md` and `advisories.json` in MechFrame list each security fix. Each entry in `advisories.json` is `{id, module, introduced, fixed, severity, summary}`:

- `id` is `MF-<year>-<number>`, such as `MF-2026-0001`;
- `module` is `kernel` or a module's id;
- `introduced` is the first version affected, and `fixed` the first fixed one, or null while there's no fix;
- `severity` is `low`, `medium`, `high` or `critical`.

A copy is affected from `introduced` up to, but not including, `fixed`, by semver precedence (`schema/advisories.schema.json`). `mechframe check` exits non-zero on any open advisory of high severity, so a site's CI fails until it is patched.

**What a change touches** (decision 0130). `updates.json` in MechFrame says, for a site's owner, what each change to the kernel or a module touches. Each entry is `{id, module, version, theme, touches, says}` (`schema/updates.schema.json`):

- `id` is the day and a few words, such as `2026-12-30-dimmed-fields`, so two branches never take the same one;
- `module` is a module's id, or `kernel`, which the template and the themes come with;
- `version`, for a module alone, is the one that brings the change; `theme`, for the kernel alone and optional, names the only theme it's for;
- `touches` is any of `design`, `settings` and `money`, or empty;
- `says` is one plain sentence.

A pull request MUST add an entry when it changes a stylesheet a site gets, a theme's `tokens.css`, the names in the template's `.env.example`, or anything a site gets of a module that takes money (`payments`, and each that requires it). CI holds it to that (`python -m tools.updates --since <commit>`). `touches` stays empty when a site's owner wouldn't see the change: the entry says that someone looked. What the check can't see needs an entry all the same: a look that changes in a component's code, a new default, a new price rule. An entry stays once it's out, since a site that's behind still reads it. An entry is new to a site when its kernel's commit is from before the entry, or its copy of the module is older than `version`.

Every module keeps a `CHANGELOG.md`. A change to this spec is recorded in `docs/decisions/` before it lands.

## 14. Authentication and authorization

MechFrame owns all of auth: the design, the data and the tests. It never hand-rolls crypto; hashing, TOTP, WebAuthn and OAuth use vetted libraries. Every rule below has a test in the auth contract suite (14.13).

**Lifted from:** VybeSite (sessions, sign-in codes, signed-in devices, Argon2id, password reset, the secret checks), Basefra.me (OAuth providers, CSRF, API keys, invites, its account-takeover fixes) and VybeMindz (session revocation, invite-only, per-resource permissions).

### 14.1 Accounts and roles

- One `auth_user` table for everyone; roles decide what an account is.
- Built-in roles are `owner` (every permission; at least one must exist), `admin`, `editor` and `member`. Sites may add custom roles.
- Staff means any account with a role other than `member`, a site's custom roles included. Staff MUST have a second factor (14.4) before reaching the admin.
- Public sign-up creates only `member` accounts. Staff roles come from an owner or admin, or from an invite that names the role.
- **Who can grant what** (decision 0013): a role can be granted or removed only by someone who holds every permission it carries. `member`, which anyone gets by signing up, is no rank (decision 0045). Only an owner grants, removes or suspends an owner, and the last owner can't be removed, demoted or suspended. Built-in roles can't be deleted. The same rules bind invites.
- The first owner is made from the server with `mechframe create-owner <email>`, which runs the site's `python -m app.owner <email>`: the address's account (made if there's none) gets the owner role, every way into it is closed, and the command prints a one-time link to set its password, a reset link (14.7). Nothing is mailed, and there's no setup token at first boot. With an active owner, only an owner's own address gets a new link; any other is refused, and an owner grants the role in Admin, People (decision 0051).
- **An account's name** (`display_name`, decision 0061) is what the site shows for the person: to staff, and on what they publish. The person sets it on their account's Profile page, and staff holding `auth.user.manage` set it in People for someone they outrank, by the same rule as suspending. It is NFC, one line, its spaces squeezed and its ends trimmed, at most 120 characters, with no control character or direction override; empty is no name. It needn't be unique, and nothing asks for one at sign-up.

### 14.2 Sign-in methods

| Method | v1 | Who |
| --- | --- | --- |
| Password | Yes | Everyone |
| Passkey (WebAuthn) | Yes | Everyone; the preferred method |
| OAuth / OpenID Connect: Google, GitHub, Discord (Apple and Microsoft set aside, decision 0114) | Yes | Everyone; each provider switched on per site |
| Email code or magic link | Yes | Members only, never as a second factor |
| SMS code | No | NIST lists SMS as a restricted authenticator (Q5) |

**Passwords**, following [NIST SP 800-63B-4](https://pages.nist.gov/800-63-4/sp800-63b/authenticators) section 3.1.1.2 and the [OWASP Password Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html):

- Hashed with Argon2id (argon2-cffi), at least 19 MiB of memory, 2 iterations and parallelism 1, which is OWASP's minimum (`ARGON2_MEMORY_KIB`, `ARGON2_TIME_COST`, `ARGON2_LANES`). Setup benchmarks the host and raises memory where it can. Hashes are upgraded at sign-in when parameters rise. Hashing runs on a pool of its own, `ARGON2_CONCURRENCY` wide; a request that can't get a slot within 5 seconds answers 503 `kernel.busy` with `Retry-After` (decision 0014).
- At least 12 characters for every account, the owner's call (Q7). That is below NIST's 15 for a password used alone, so the blocklist below, the rate limits in 14.6 and passkeys offered first make up the gap. Staff always have a second factor, which puts them above NIST's 8. At least 64 characters are accepted; MechFrame caps input at 256 to bound hashing cost.
- Unicode allowed and NFC-normalized, with each code point counted as one character.
- No composition rules, no forced rotation, no hints and no security questions.
- Checked against a bundled common-password list and the Pwned Passwords range API, where only the first 5 characters of the SHA-1 leave the server. If the API is down, the password is accepted and the miss is logged. A refused password is always explained.

**Passkeys.** The `webauthn` library, discoverable credentials, and user verification required when the passkey is the only factor. An account may hold several named passkeys (up to 20), and any of them can serve as a second factor (decision 0028):

- Each ceremony's challenge is 32 random bytes, kept as a keyed hash, valid 5 minutes and used once. The relying party is `SITE_URL`'s host and the origin is its origin; attestation is `none`.
- Registering needs step-up and a verified address (14.3), asks for a discoverable credential with user verification, and is bound to the session that started it.
- A passkey alone signs anyone in, staff included, with no second-factor step: a verified passkey is two factors. The sign-in asks for no email, and anything wrong gets the same answer.
- A sign count that doesn't rise, when either count isn't zero, is refused as a cloned authenticator.

**OAuth and OpenID Connect** (Authlib as the client)

- Authorization code flow with PKCE (S256), a `state` tied to the browser session, and a `nonce` for OpenID providers. The state is kept as a keyed hash for 10 minutes and used once, bound to the browser by the cookie `__Host-mf_oauth`, with the verifier and nonce sealed beside it; a callback with any other state is refused before anything else happens (decision 0095).
- Redirect URIs match a per-site allowlist exactly: `SITE_URL` + `/api/auth/oauth/<provider>/callback`, nothing else.
- ID tokens are checked for issuer, audience, expiry, nonce and signature (RS256) against the provider's published keys.
- A provider that isn't OpenID gives no ID token: who signed in is read from its own API with the access token the code's exchange gave, server to server, and a read that fails, isn't 200 or isn't the JSON its provider documents signs no one in. Discord's is `/users/@me`, an object, with the scopes `identify` and `email`: its `id`, digits only, is the subject (decision 0112). GitHub's, for an OAuth app with the scope `user:email`, is `/user`, an object, its `id` the subject, and `/user/emails`, a list read 100 at a time, ten pages at most, for the address; its token is asked for with the client's id and secret in the form's body (decision 0113).
- A provider is switched on by its client id and secret: a pair the owner saves in Settings → Sign-in, sealed, the owner's alone (`kernel.oauth.manage`), wins over the host's `OAUTH_<PROVIDER>_CLIENT_ID` and `_CLIENT_SECRET` (decision 0095). Google, Discord and GitHub (decisions 0112 and 0113); Apple and Microsoft are set aside until the owner asks for them (decision 0114).
- An outside sign-in is one factor: an account with a second factor still gives it. A new identity matching no account signs up only while sign-up is open and only when the provider says its address is verified: an unverified one makes no account, which would be pre-claiming (14.3).
- Each provider that's on has a button on Sign in and on Create an account, drawn as that provider's own rules ask, and a row under Connected accounts on the account page (decision 0111). Discord's is its Blurple with its own white Symbol (decision 0112, amended); GitHub's is words alone until a board draws its mark (decision 0113).
- **A browser refused at `/start` or `/callback` gets a page, never JSON:** a request whose `Accept` has `text/html` is sent to a fixed address on the site, with nothing of the request in it. Anything else gets the problem and its status (decision 0111).
- Provider access tokens are not stored unless a module needs the provider's API. When stored, they are sealed.

**Email codes and magic links**

- Members only, and never a second factor. NIST forbids email as an out-of-band authenticator, so this counts as low-assurance convenience, like a password reset. A code or link replaces the password: a member who has a second factor still gives it (decision 0021).
- A 6-digit code or a 32-byte link token, valid 10 minutes, single use, stored as a keyed hash (14.12). Five wrong tries end it. A resend waits at least 60 seconds.
- One live mail per account: a new code voids the last code and link, and signing in with either uses up both. The account is checked again at use, so one made staff, suspended or moved to another address since the mail isn't signed in (decision 0021).
- A link opens a confirm page, and only that page's POST signs in. Mail scanners that pre-open links can neither use them up nor sign anyone in.

### 14.3 Linking accounts without takeovers

- An outside identity is keyed by the provider plus the provider's subject id, never by email.
- A new provider identity links to an existing account automatically only when the provider says its email is verified and the existing account's email is verified too. Otherwise the person signs in the usual way first, then links from account settings.
- GitHub: only the verified primary email from its emails API counts; its `/user` address, the public one, never does (decision 0113). Discord: only an address its `verified` marks JSON's `true` counts (decision 0112). Apple: relay addresses are stored as given. A provider's name is saved at the identity's first use when the account has none, because Apple sends it only then.
- Linking from account settings and unlinking both need step-up (14.4). Unlinking is allowed only while another sign-in method remains: a password, a passkey or another provider. Every link and unlink is audited and emailed.
- **No pre-claiming an address:** a provider link, a second factor or a passkey can be added only once the account's email is verified, so whoever signs up with someone else's address can't leave a way in for the real owner to inherit.

### 14.4 Second factors and step-up

- TOTP (RFC 6238, pyotp): 6 digits, 30-second steps, one step of drift either way, the secret sealed at rest, and a code refused if its step was already used.
- Recovery codes: 10 single-use codes, stored as keyed hashes and shown once. Making new ones voids the old.
- Passkeys count as a second factor: the sign-in's second-factor step and step-up each ask for options for the account's passkeys, then take one (decision 0028). As a second factor user verification is preferred; at step-up it is required.
- Removing any passkey is a second-factor reset (14.5), whatever factors remain (the owner's answer; decision 0028). Renaming one opens nothing and changes nothing else.
- A second factor counts only once confirmed: a TOTP secret set up but never confirmed with a code is not one.
- Setting up a TOTP needs step-up and a verified address (14.3), and a confirmed TOTP is removed before another is set up, so a setup never takes away a factor that works. A new setup replaces one not yet confirmed. Confirming takes a right code, which then can't finish a sign-in, and gives 10 new recovery codes; a wrong code counts as a failed step-up (14.6). Setup and confirm give way to a reset that lands while they wait (decision 0026).
- Removing a confirmed TOTP takes its recovery codes with it and is a second-factor reset (14.5). New recovery codes need a confirmed TOTP. Sign-in's second-factor step and step-up by TOTP lock the account before checking the code, as every route that touches an account's factor, session or token rows does (decision 0027).
- Required for staff. Optional for members, unless the site's setting requires it.
- Step-up: changing email, password, second factors or passkeys, linking or unlinking a provider, creating API keys, changing roles or payout details, sending an invite, and deleting the account all need a sign-in within the last 10 minutes (`require_recent_auth`). A page about to send the browser to an address that needs one asks first, at `POST /api/auth/step-up/recent`, which changes nothing (decision 0111).

### 14.5 Sessions

Web sessions are opaque random tokens kept in a cookie and checked against the database on every request, so any session can be ended instantly. No session token is ever readable by JavaScript.

- The token is 32 random bytes in the cookie `__Host-mf_session`, set HttpOnly, Secure, SameSite=Lax, Path=/. The database stores only its SHA-256.
- A new token is issued at sign-in, at step-up and on any role change, so a session can't be fixed in advance. Each session records the account's `role_version`; a role change raises it, the session's next request gets a new token, and the old one stops working.
- Each session records when it started, when it was last seen, the user agent, a device label and a coarse location. The account page lists them, with sign-out for each and "sign out everywhere else" (VybeSite `SignedInDevices`).
- `auth_user.session_epoch` goes up on a password change, a reset, a second-factor reset (removing a confirmed TOTP or any passkey, the owner's answers; decisions 0027 and 0028) or a suspension, which ends every older session. Removing a TOTP or a passkey keeps the session it came from, with a fresh device cookie, as a password change does.
- A password change keeps the session it came from, at the new epoch and with a fresh device cookie, and ends every other; it gives way to a reset that lands while it runs (decision 0025).
- CSRF: SameSite=Lax plus an Origin check on every request that changes state (VybeSite `same_origin.py`).
- **Known devices:** a browser that has signed in to an account keeps a signed, HttpOnly `__Host-mf_device` cookie naming that account. Over the account's failure limit (14.6), the right password still signs in on such a browser, so strangers' guesses can't lock an owner out. The cookie survives sign-out, is never the session, and helps no other account.
- Native and third-party clients (14.14) get short-lived access tokens and rotating refresh tokens instead. Reusing an old refresh token revokes the whole chain.

| Account | Idle timeout | Absolute limit |
| --- | --- | --- |
| Member | 14 days | 30 days |
| Staff | 8 hours | 7 days |

Both limits are site settings (Q6).

### 14.6 Abuse protection

| Action | Default limit |
| --- | --- |
| Password sign-in | 10 per IP per minute; past 5 failures on one account in 15 minutes, 10 in an hour or 20 in a day, every password waits, the right one too, except on a known device (decision 0019) |
| Code or link sent | 3 per email per 15 minutes; 10 per IP per hour |
| Password reset request | Same as a code send |
| New verification link | 3 per account per 15 minutes; a request within 60 seconds of the last link sends nothing (decision 0023) |
| Email change | 3 per account per 15 minutes; a request within 60 seconds of the last link sends nothing; past 3 mails to one address in 15 minutes, no more (decision 0024) |
| Sign-up | 5 per IP per hour; past 3 sign-up mails to one address in 15 minutes, the same answer and no notice or new link sent, though a new account's first verification link always goes (decision 0020); a new link waits 60 seconds after the last (decision 0104) |
| Passkey sign-in | 10 per IP per minute for each of its two steps (decision 0028) |
| Invite sent or resent | 20 per account per hour; 3 mails to one address in 15 minutes (decision 0099) |
| Invite opened or accepted | 10 per IP per minute for each (decision 0099) |
| Second-factor check | 5 failures per sign-in, then the sign-in starts over; past 10 failures on one account in an hour, its challenges wait out the hour (decision 0019); a passkey counts as a code does (decision 0028) |
| Step-up | 5 failures per session in 15 minutes, then the session ends; a wrong current password at a password change counts as one (decision 0025), and so does a wrong code confirming a TOTP (decision 0026) or a wrong passkey (decision 0028) |

- No permanent lockout, since that would let anyone lock out anyone. After 10 failures on one account in an hour, a Cloudflare Turnstile challenge MAY be added. NIST's ceiling is 100 consecutive failures; MechFrame stays far below it.
- Sign-in, sign-up and reset give the same answer, in similar time, whether or not the account exists. A missing account, or a stored value that isn't an Argon2 hash, still costs one Argon2 verify, against a dummy made at start-up. A code ask, a try at a code and a reset request have no hash to hide behind: they answer no sooner than a fixed floor of 0.2 seconds, far above the few queries a known address costs (decisions 0021 and 0022). A limit refused answers 429 `kernel.rate_limited` with `Retry-After`, the same for an account that exists and one that doesn't.
- Limits keyed on an email use the normalized address, so case variants share one budget.
- Sign-up with an address that already has an account sends that address a notice instead, and answers exactly as for a new one.
- Rate-limit windows run on real time, not on `kernel.clock`, and so do the sign-in waits, which are tiers of windows (decision 0019). Expiries and the resend wait read `kernel.clock` (decision 0013).
- Security emails are never notices (section 6's `notifications`): nobody can turn them off. They go out on a sign-in from a new device, a password change, an email change (to the old address, with an undo link valid 7 days), a second factor or passkey added (with an undo link valid 7 days, decision 0030) or removed, new recovery codes made, an API key created and a provider linked.

### 14.7 Account lifecycle

- **Sign-up modes,** per site: open, invite-only or closed (VybeMindz `invite-only-access-control`), closed until a site opens it (decision 0020). The settings section `kernel.auth` holds the mode, set on the admin's Site tab; until it's saved, the deploy's `SIGN_UP_MODE` stands (decision 0046). An invite-only site's accounts come from invites, and an invite works in every mode, `closed` too. `GET /api/auth/sign-up` says the mode to anyone, and the sign-up page reads it before it draws a form: unless the site is open it says so, with the way to sign in (decision 0164).
- **Invites** (decision 0099): staff holding `auth.user.manage` and `auth.role.assign` give an address a role before it has an account, with step-up, at `POST /api/auth/admin/invites`; `owner` is never invited, and a role is invited to only by someone who could grant it (14.1). The site's mail alone carries the link, single use and valid 7 days, so opening it proves the mailbox: whoever opens it picks a password and has a confirmed account holding `member` and the role, and is signed in nowhere. One invite waits per address, and one that ended is replaced by the next; resending it makes a new link on the resender's word, and revoking it kills the link. An invite is worth what its sender could do now: it's refused at acceptance, with the same 400 as a used link, if the sender isn't active, has no second factor, or no longer holds both permissions and the role's. A suspension voids its sender's invites for good, deleting a role voids the invites to it, and a sender's deletion takes theirs. An address with an account is refused with 409, except an unconfirmed one holding no other role, passkey, authenticator or provider, which the invite claims as a reset does: its password, name, sessions and live links and codes go. `kernel.prune_invites` deletes each invite 30 days after its end, and deleting an account deletes the invites sent to its address.
- **Email verification** is required before posting public content or linking a provider. The link lasts 24 hours, works once, verifies only the address it was sent to, and signs nobody in (decision 0020). A signed-in account can ask for a new one, which voids the last; once the address is verified it is told so (decision 0023). Signed out, the sign-up form sent again with the account's own password asks for one too, with the answer every sign-up gets (decision 0104). Unverified accounts are removed 7 days after their address was set (at sign-up, an email change, or an email change's undo, which so gives the address it puts back a full week), by the kernel's hourly job; an account holding any role but `member`, and a suspended or departing one, never is (decision 0035).
- **A name and the news at sign-up** (decision 0104): `POST /api/auth/sign-up` takes `name`, by the rules of 14.1, and `news`. Neither touches an account already there, and neither changes the answer. The wish for the news is kept on the link's row alone, so an address never confirmed leaves nothing; the email that carries it says that confirming signs them up, since someone else may have ticked the box.
- **Email change:** step-up, then the new address confirms the change within 24 hours; the old one stays active until then and gets the undo link, valid 7 days. Confirming marks the new address verified. A change link dies if the session epoch changes first (a reset, a password change, a suspension). An undo restores the old address, ends every session and voids every way in sent since, but never an earlier undo link. An address that has an account is sent a notice, not a link, and the answer is the same (decision 0024).
- **Password reset:** a 32-byte token, valid 30 minutes, single use, stored hashed. Success raises the session epoch and sends a security email. Staff get resets too: a reset signs nobody in and leaves the second factor in place. One link is live per account, and asking again within 60 seconds sends nothing. A refused new password leaves the link working. Success also voids the account's live sign-in codes, links and second-factor challenges, clears the address's failed sign-ins, and marks the address verified, which gives a pre-claimed address back to its real owner (decision 0022).
- **A second factor someone else added:** a reset leaves it in place, so the mail sent when a passkey or TOTP is added carries an undo link, valid 7 days. It removes that factor (a TOTP with its recovery codes) if it is still there, ends every session and voids every live way in, and signs nobody in. Undo links outlive resets, every other change and each other, so the owner can undo each factor after resetting (decision 0030).
- **Suspension:** by staff holding `auth.user.suspend` (admins by default), with step-up, at `POST /api/auth/admin/users/{id}/suspend`, or as a moderation ban, which needs step-up too; `POST .../restore` restores. It raises the session epoch, so every session ends and stays ended after a restore; it's audited, emitted as `auth.user.suspended` (`auth.user.restored` on restore) and mailed to the person with the reason. Nobody suspends themselves, only an owner suspends an owner (so never the last one), and anyone else only by someone holding every permission they hold; the actor's row is locked with the person's and must still be active, so two owners can't suspend each other at once (decision 0039).
- **Time-out:** staff holding `kernel.moderation.act` can stop a member posting for an hour to 30 days (`auth_user.timed_out_until`); they still sign in and read. Every module route that posts uses `moderation.can_post`, which answers 403 `kernel.timed_out` until it ends (decision 0039).
- **Deletion** (decision 0096): `POST /api/auth/account/delete` asks, with step-up and a confirmed address (what a module holds by address could otherwise be someone else's), and answers 202 with the day the account goes. The site's last active owner is refused with 409 `auth.last_owner`; an owner's request locks `owner`'s role row first, so two owners asking at once take turns. Asking ends every session, this one too, voids the account's live sign-in codes, links, reset link and email-change link (never an undo link), and mails the date. For 14 days the account is `deleting`, and any sign-in that finishes, after its second factor, cancels it and says so by mail; a reset signs nobody in and cancels nothing. Then the hourly job `kernel.delete_accounts` takes each due account in a transaction of its own: every installed module's `delete_user_data` runs (hook 7) with the account's address, or with `privacy.by_account(id)` (the id in angle brackets at `account.invalid`, an address no form has ever taken: the kernel's address check refuses `<` and `>`) if the address is no longer confirmed, so nothing held at it is erased; the account's copies of its data go; moderation cases keep their record without the person's words, and their reports lose the note (a report being made holds its author's account until its case is made, so none brings the words back); the row goes with its sessions, factors, identities and roles, which frees the address; `auth.user.deleted` is recorded under the account's id and emitted; and a confirmed address is told. A hook that raises holds back that account alone, logged with the module's id and the account's, never the address, until the next hour. The audit log keeps the account's id, never its name or address (14.10).
- **Export:** a ZIP of JSON from every module's `export_user_data`, built as a job and sent as an expiring download link (hook 7, decision 0052). `POST /api/auth/account/export` asks, with step-up and a confirmed address (what a module holds by address could otherwise be someone else's), once an hour and with storage on; the job `kernel.privacy_export` writes `kernel.json` (the account, its roles and its security activity) and one `<module>.json` for each exporting module to private storage, and mails a link to `GET /api/auth/account/exports/{id}`, which sends the account's own signed-in owner to a 5-minute signed download and anyone else to a 404. A copy and its file go after 7 days (`kernel.prune_exports`, hourly); a copy whose last try failed is marked failed and its owner told. The account page's "Your data" card asks for one.

### 14.8 Authorization

- Permissions are strings, `<module>.<resource>.<action>`, declared in each manifest with default roles. Owners hold all of them. The kernel's own (`auth.*` and `kernel.*`) are declared in `kernel/kernel.json`, and a test holds the auth migration's seed to that list.
- Roles map to permission sets that staff can edit in the admin (decision 0045): a site's own roles are made, changed and deleted under `auth.role.manage`, each only by someone holding every permission it has or would have; the built-in roles stay as the manifests declare them, and a role someone holds isn't deleted. A change raises its holders' role version (14.5). `member` is no rank: granting or removing it never needs a module's permission for members.
- Per-resource overrides grant or deny one permission on one thing, such as a single forum category (VybeMindz `per-resource-permission-overrides`), for one person or one role. A denial beats a grant, and a person's own override beats their role's.
- `require_owner_or(permission)` covers "your own, or staff with the permission".
- Entitlements (hook 9, decision 0052) are not permissions: what a person may open because they bought it, joined or were given it is a module's own record, asked through `require_access` and `kernel.entitlements`. No role, override or Roles page holds one. An owner passes every such lock, and a lock may name a permission whose holders pass it too, to preview what they manage.
- Deny by default. The server checks every time; the front end's `can()` only hides buttons.

### 14.9 API keys

- For machines only, never for people signing in.
- Format `mf_<live|test>_<8-character id>_<32-byte secret>`, shown once. Only the secret's SHA-256 is stored, which is enough for a random secret.
- Scoped to some of the creator's permissions, expiring after 90 days by default, recording last use, and revocable. A key acts with the permissions its scopes and its creator hold now, so a role removed narrows it, and a suspended or deleted creator's keys stop working.

### 14.10 Audit log

- `kernel_audit_event` is the one audit log, auth's and every module's, written through `audit.record` (section 6, decision 0037). It is append-only: Postgres refuses to change an entry, to empty the table, and to delete an entry but in the nightly pruning. Auth records sign-ins and failures, second-factor and passkey changes, password and email changes, name changes (never the name itself), provider links, role changes, ended sessions, API keys, suspensions and deletions; modules record what they act on. A deleted account's entries stay as they were written, its IP and browser among them, until the pruning (decision 0096).
- Each row holds the time, actor, subject, action, result, target, IP, user agent and details. Rows are kept 1 year by default (`AUDIT_KEEP_DAYS`, at least 30), then `kernel.prune_audit` removes them.
- Staff holding `auth.audit.read` see all of it (`GET /api/kernel/admin/audit`, behind the admin gate), filtered by person, action (several at once), target and time, each page naming the people its entries do and saying how long entries are kept; the admin's Activity page reads it (decision 0044). Each person sees their own security activity on the account page (`GET /api/auth/activity`), told whether they did it but never which staff member did. Moderators holding `kernel.moderation.act` see a narrower slice, moderation and suspensions only, with no IP or browser (`GET /api/kernel/admin/moderation/log`, decision 0039).

### 14.11 Tables

| Table | Holds |
| --- | --- |
| `auth_user` | Email, verified time, when the address was set, password hash, display name, status, session epoch, the end of a time-out, timestamps |
| `auth_role`, `auth_user_role`, `auth_role_permission` | Roles and their grants |
| `auth_permission_override` | Per-resource grants and denials |
| `auth_identity` | Linked providers: provider, subject, email, verified flag |
| `auth_passkey` | Credential id, public key, sign count, name, last use |
| `auth_totp` | Sealed secret, last used step |
| `auth_recovery_code` | Keyed hashes of the codes, unique per person; used time |
| `auth_session` | Token hash, user, start, last seen, expiry, user agent and device details |
| `auth_token` | One-time tokens as keyed hashes: verification, reset, sign-in code, magic link, email change, invite, second-factor undo. A 32-byte token is unique by its hash; a 6-digit code is found by its purpose and address. An invite belongs to its sender and keeps the invited address and the role; one waits per address (decision 0099) |
| `auth_api_key` | Id, secret hash, scopes, expiry, last use |
| `kernel_audit_event` | The audit log, every module's: auth's table renamed when it became the kernel's (decision 0037) |
| `kernel_moderation_case`, `kernel_moderation_report` | One case per reported thing, at most one open, with the excerpt as first reported, and the reports on it; closed cases go after `AUDIT_KEEP_DAYS` (decision 0039) |
| `kernel_export` | A copy of an account's data asked for: its status (`queued`, `ready` or `failed`), its private file's key, and when it goes, 7 days on; an account deleted meanwhile leaves it, its owner null, for the prune (hook 7, decision 0052) |
| `kernel_vocabulary`, `kernel_term`, `kernel_term_link` | The vocabularies modules declare (made on first use, kept in step with the manifests), their terms (a slug unique in each, a parent in a hierarchical one, a position), and a term's links to a module's content by type and id, with no foreign key to the module's row (decision 0052, hook 2) |
| `kernel_search_document` | One row per public thing site search finds, by content type and id: its title, plain-text body, path and text search language, and the words Postgres keeps from them in a GIN index; no foreign key to the module's row (decision 0052, hook 3) |
| `kernel_upload` | A file a browser is sending straight to the bucket: its module, the module's key, its type, size and bucket, who sends it, when it was spent (`finish` or `cancel`), and when its ticket runs out, a day on; deleted by `kernel.prune_uploads` with what its own key holds once its day is out; an account deleted meanwhile leaves it, its sender null (decision 0080). For a file in parts, the store's id for it and the size its parts share, but for the last (decision 0115) |
| `kernel_revision`, `kernel_trash` | What staff wrote, as each save left it, and what they deleted, for 30 days, by content type and id with no foreign key to the module's row; who saved or deleted it, null once that account is gone, and whose own it is, if anyone's (hook 15, decision 0134) |

### 14.12 Crypto and secrets

- Random values come from Python's `secrets`, and every token check is a constant-time comparison.
- Sign-in codes and recovery codes are kept as HMAC-SHA256 under SECRET_KEY, over their purpose, owner and value. A 32-byte one-time token, found by its hash, is keyed over its purpose and value, with its owner and address kept beside it and checked after the lookup (decision 0012, amended). Session tokens and API-key secrets, 32 random bytes each, keep a plain SHA-256.
- **A one-time token in a mailed link follows a `#`,** never in the path or the query: `/auth/reset#token=…`. A browser keeps that part to itself, so the site's server, its host and their logs are never sent it. The page reads it, takes it out of the address bar and sends it in a POST's body when its button is pressed. It reads `?token=` too, for links mailed before. A link that only stops or starts one kind of email may keep its token in the query, where RFC 8058's one-click unsubscribe needs it (decision 0147).
- Every foreign key has an index.
- Secrets at rest (TOTP secrets, stored provider tokens) are sealed by kernel crypto with MultiFernet, so keys rotate without downtime.
- Outside debug, the app refuses to start on a default, placeholder or short secret (VybeSite's check).

### 14.13 Contract tests

These run against the HTTP API, not Python internals, so the same suite can test a TypeScript port later (section 19). Each MUST exist before auth ships. The routes they call are written down in `docs/contracts/auth-api.md`; time, mail and outside providers are driven through the harness's test-support routes (decision 0010).

- [ ] Sign-in, sign-up and reset answer the same for a known and an unknown email
- [ ] A reset, code or link token works once, and never after it expires
- [ ] Opening a magic link with GET alone signs nobody in
- [ ] A TOTP code can't be replayed within its step
- [ ] Staff without a second factor can't reach any admin route
- [ ] Every action listed under step-up (14.4) demands it
- [ ] A password change ends every other session
- [ ] A provider identity with an unverified email never links automatically
- [ ] An OAuth callback with a wrong or missing `state` is refused
- [ ] A state-changing request from another origin is refused
- [ ] The session token changes at sign-in and on a role change
- [ ] Each rate limit in 14.6 triggers at its threshold
- [ ] A route with no declared access fails the route audit
- [ ] Deleting an account runs every module's delete hook
- [ ] An invite works once, for 7 days, and gives only a role its sender could grant now

### 14.14 Later: desktop and mobile

- Native apps sign in with OAuth 2.0 for Native Apps (RFC 8252): the system browser, PKCE, and a loopback or claimed HTTPS redirect. The owner's `oauth-pkce-desktop` skill covers this.
- They receive the token pair from 14.5 instead of a cookie.

## 15. Security baseline beyond auth

The kernel sets these defaults for every site, and a module MUST NOT weaken them.

- **Headers:** a strict Content-Security-Policy with no inline style, and no inline script but one of the kernel's own, allowed by its SHA-256 hash and sent only by a site that offers light and dark (section 8, decision 0148), HSTS, `frame-ancestors 'none'`, Referrer-Policy and Permissions-Policy (VybeSite `security_headers.py`).
- **Third-party hosts:** a module declares the https origins it needs (`CSP` in its `__init__.py`), each in one of `script-src`, `img-src`, `connect-src`, `frame-src`, `media-src`, `form-action` or `font-src`, and they join the policy only while the module is on, each with a test. `script-src` takes exact hosts, never a wildcard. The one source that isn't an https origin is `media-src`'s `blob:`, for a file the page plays from an address of its own making: media's Video tab measures a picked video before it's sent (decision 0083). An entry's third item is the host's consent category, `analytics`, `marketing` or `media`; with two items it's `necessary`, and the start refuses any other (decision 0052). The policy doesn't change with consent: what waits for it is the web app (section 8). While `STORAGE_PUBLIC_URL` is set and https, the kernel adds the public bucket's origin to `media-src`, so audio a module stores there plays in the site's own `<audio>` (decision 0070).
- **User HTML:** Markdown is rendered on the server (`kernel.markdown.render`, decision 0055), and any HTML is cleaned against an allowlist with nh3.
- **SVG from a model** (decision 0065): it is cleaned to an allowlist and rebuilt by the kernel (`kernel.svg.clean`), refused outright for a DOCTYPE or an entity, and only ever kept or served as a PNG. The browser sees the drawing only as an `<img>` of a `data:` address, where nothing in it runs, and a route that takes it back cleans it again.
- **Uploads:** the type is checked from the file's bytes, images are re-encoded with Pillow and stripped of metadata, sizes are capped, and files live in object storage. Anything that isn't an image is served as a download.
- **Object storage:** private files are reached only through short-lived signed links: 5 minutes unless asked, 6 hours at most, and always a download. Public files live in a second bucket at its own address. A file an outside provider must fetch, such as a print file, gets a public, unguessable key that its module deletes when the job ends. Only PNG, JPEG, GIF, WebP and AVIF whose bytes match are stored inline; everything else, SVG included, is stored as a download (decision 0032). A file too big for a route goes from the browser straight to the bucket in one PUT whose signature fixes its type, length and `attachment`, so it's a download whatever its type. It lands on its ticket's own key; the app copies it to the module's key and checks the copy's size, type and first bytes before the module keeps it, and deletes both otherwise, so nothing the link sends later reaches a file the site serves. A file over 16 MB from a module that asks goes in parts instead (decision 0115): the type and `attachment` are fixed when the upload begins, each part's link fixes its number and length, and the app joins the parts at the module's key, makes the same checks and deletes the file if one fails; the store refuses a part sent after the join. `connect-src` allows the store's address while storage is set, and the bucket's CORS allows PUT, GET and HEAD from the site's own address (decision 0080). Large files never go in Postgres.
- **Outbound requests:** private and link-local addresses are blocked for user-supplied URLs, and every call has a timeout.
- **Webhooks:** incoming ones are signature-checked with a replay window (Stripe's included). Outgoing ones are HMAC-signed.
- **Secrets:** environment variables only, never in the repo or in logs. gitleaks runs in CI.
- **Python dependencies:** compiled with uv, hash-pinned, and checked with pip-audit (section 16's security row says when an advisory may pass).
- **npm dependencies:** lockfile installs only, and `ignore-scripts=true` in `.npmrc`, since install scripts are how the 2025 npm worms spread. Each new package is justified in its PR.
- **Provenance:** every module records its source in `source`. Nothing from the client folder named in `docs/private/README.md` or other client-confidential material enters MechFrame. VybeSite's private brand check runs on any code lifted from VybeSite before it lands.
- **Licenses:** MechFrame is proprietary, and selected modules MAY be released under MIT. Each module states its license in `source`, and third-party code is listed in a NOTICE file.

## 16. Quality gate

A module is `stable` only when it passes every row below in CI. `mechframe check` runs the same checks inside a site. CI runs on every pull request, every push to `main` and weekly (decision 0015). The end-to-end, accessibility, public-pages and tokens rows run from K4, when there are pages to run them on.

| Area | Bar | Tool |
| --- | --- | --- |
| Backend tests | Every service function and route, including each permission path; 85% line coverage of the module as the default floor | pytest, coverage |
| Contract tests | HTTP-level tests of the module's API that don't import its Python | pytest with httpx against the running app |
| Migrations | Upgrade, downgrade, upgrade on an empty and a seeded database | pytest |
| Front end | A component test for every page and widget | Vitest, React Testing Library |
| End to end | A smoke test for every public, member and admin route | Playwright |
| Types and lint | mypy strict, tsc strict, zero warnings from ruff and ESLint, Black formatting |  |
| Accessibility | No serious or critical violations on any page | axe via Playwright |
| Public pages | Server-copy test passes (section 9); title, description, one `h1`, canonical, JSON-LD | Playwright, the SEO gate |
| Security | Auth contract tests (14.13) when auth is touched; gitleaks clean; pip-audit clean but for advisories with no fix, in a part of the package nothing here uses, each with the owner's yes, on the expiring allowlist (`tools/pip_audit_allow.json`, 90 days at most; a site's CI goes by the same list, `python -m tools.pip_audit --site <dir>`; decision 0116); npm audit clean but for advisories with no fix that reach only the build and test tools, nothing a visitor can drive, on the expiring allowlist (`tools/npm_audit_allow.json`, 90 days at most) |  |
| Tokens | No hard-coded colors; every theme defines the required tokens, meets their contrast pairs and stops motion under reduced motion | ESLint's rule for TypeScript, `tests/test_themes.py` for CSS and the themes |
| Docs | `module.json` validates; `MODULE.md` has every required section | `tools.validate_schemas` in CI, over the repo's modules (decision 0094) |

## 17. The AI-facing layer

Any agent starts at `AGENT-GUIDE.md`, picks from `catalog.json` and recipes, and confirms its module list with the owner before copying anything. Everything it reads is plain Markdown and JSON, so the flow doesn't depend on Claude.

**The flow in `AGENT-GUIDE.md`**

1. Read the brief. Ask at most 3 questions, and only ones whose answers change the module list: who the visitors are, whether they get accounts, whether money changes hands, what content the site publishes.
2. Match a recipe whose `fits` lines describe the site. If none fits, start from `minimal`.
3. Propose the module list. Give one line on why for each, from its `use_when`, and list the modules considered and dropped, from their `avoid_when`.
4. After the owner confirms, run `mechframe new <site> --recipe <name>`, then `mechframe add` for each change to the recipe.
5. Set the theme, settings and env vars, and write the site's `CLAUDE.md`.
6. Build the site's own pages in `site/`.
7. Run `mechframe check` and the tests, and report the exact results.

**`MODULE.md`, required sections:** what it does; use when and avoid when; what it adds (routes, tables, slots, permissions, events); settings and env vars; install notes; extension points; known limits; source and license.

**A recipe**

```json
{
  "id": "local-business",
  "name": "Local business",
  "fits": ["A shop, studio or service with a location and opening hours", "Wants to be found in local search and AI answers"],
  "modules": ["pages", "contact", "blog", "media", "status"],
  "settings": {"auth.signup_mode": "closed"},
  "theme": "machined-light"
}
```

**Starter recipes:** `minimal`, `local-business`, `artist-or-band`, `saas-landing`, `community`, `shop`, `publication`.

**`catalog.json`** is generated by `mechframe catalog` from every built module's manifest (scaffolds and `planned` modules left out) and holds only what picking needs: id, name, version, status, category, summary, `use_when`, `avoid_when`, `requires` and `conflicts`, in id order with no timestamp. An agent can read the whole library in one small file.

**The MCP server** (decision 0145, `dev plans/contracts/mcp-server.md`). `python -m mechframe mcp` lets any AI tool that speaks the Model Context Protocol build and keep a site, on its user's own computer, over stdin and stdout.

| Tool | Does |
| --- | --- |
| `how_to_start` | Answers `AGENT-GUIDE.md`, every module's `use_when` and `avoid_when`, the recipes and the themes |
| `read_guide(name)` | A module's `MODULE.md`; `settings`, every variable; `themes`, how each looks |
| `check_site(site)` | `mechframe check` |
| `new_site`, `add_module`, `remove_module`, `offer_light_and_dark`, `update_site` | `mechframe new`, `add`, `remove`, `twin` and `upgrade`, each with its plan first |

- **It needs no checkout.** It downloads MechFrame from its repository, asks for a newer one at most hourly, and works from the last one when it can't. It takes the branch `released` (section 12), or `main` while there's no such branch, and each answer names the commit. The work is done by that download's own CLI, so code and files are always of one commit. `--checkout <dir>` uses a clone as it is.
- **The plan first.** Called without `plan`, a tool that writes MUST write nothing, and answers with what it would do and a code. It writes only when called again with that code, and only while it would still do exactly that: a site, a MechFrame or an argument that changed since is refused.
- **Its reach.** It MUST write only inside the folder it was started for (`--folder`), links followed, and never in a whole home folder or disk. It MUST refuse to change a site that isn't in Git or has a change not committed. It never runs a site's code, opens a database, deploys, makes an owner or asks for a key: it answers with the commands to run. It talks to MechFrame's repository alone and sends nothing about its user.
- **Its library** is pinned in `requirements-mcp.txt`, which no site takes. Its tests run on Windows, macOS and Linux.

## 18. Platform bindings: desktop and mobile later

A module's capability (data, services, API) is shared by every platform; only its bindings differ. v1 ships `web` bindings only, but these rules apply now so later platforms need no rework.

- **No business logic in a binding.** Anything a desktop or phone app would also need lives in the capability and is reached through the API.
- **The API is the contract.** The kernel's `openapi.json` and each module's are committed, made by `python -m tools.openapi`, so clients for other platforms can be generated from them (C# for Avalonia, and whatever mobile stack is chosen), as the web's is (decision 0042).
- **Tokens are the theme.** Themes are authored once in `tokens.json` and generated per platform, as the Depth design system already does for React, Avalonia and JUCE.
- **Folders are reserved now.** `modules/<id>/avalonia/` and `modules/<id>/mobile/` sit beside `web/` when those bindings arrive, and `bindings` in the manifest lists which exist.
- **Auth for native apps** follows 14.14.

## 19. Validation plan, roadmap and the TypeScript port path

v1.0 was frozen on 2026-12-27 (decision 0091), once blog, chat (`community`) and payments had been extracted against this spec and passed the quality gate (`dev plans/2026-12-06-v1-gate-evidence.md`). Those three differ the most: content with admin and SEO, realtime, and outside webhooks.

```mermaid
flowchart TB
  p1["1. Spec v0.1: the draft plus the owner's answers"] --> p2["2. Kernel: lifted from VybeSite, auth built to section 14"]
  p2 --> p3["3. Validate the spec: blog, chat and payments extracted against it"]
  p3 --> g1{"Gate, passed 2026-12-27: all three pass the quality gate, v1.0 frozen"}
  g1 --> p4["4. Module waves: VybeSite parts first, then VybeMindz, Basefra.me, Brewr"]
  p4 --> p5["5. Picker: recipes, the mechframe CLI, AGENT-GUIDE"]
  p5 --> g2{"Gate: first real site (the new Vibrant Mindz site) built from a brief"}
  g2 --> p6["6. After v1.0: TypeScript port study, judged by the same contract tests"]
```

Each gate has to be passed before the next phase starts; the TypeScript study comes only after the first real site, the new Vibrant Mindz site, has shipped.

### After v1.0: the TypeScript port path

Owner's note (2026-11-12): once v1.0 ships, we work on ways to reduce the cost and risk of porting the backend to TypeScript. v1 already builds in the following, so that study starts from a good place.

| Built into v1 | Why it keeps a port cheap |
| --- | --- |
| The HTTP API, described by a committed `openapi.json`, is the contract | A TypeScript backend implements the same contract, and the front end doesn't change |
| Contract tests run over HTTP (14.13, section 16) | The same suite judges the ported backend |
| Errors follow RFC 9457; events and settings export as JSON Schema | No wire format is Python-specific |
| Pydantic runs in strict mode | No silent type coercion that a port would have to copy |
| Standard credential formats: Argon2id PHC strings, RFC 6238 TOTP, SHA-256 token hashes, WebAuthn | Existing accounts, passwords and passkeys survive a port without resets |
| Each release also exports `schema.sql` | A TypeScript ORM such as Drizzle or Kysely can take over the schema |
| The front end is already TypeScript | Only the backend moves |

**The study**

1. Port one small module, such as contact, to a TypeScript backend (Hono or Node, with Drizzle) and run it against the same contract tests.
2. Measure the effort, the bugs the contract tests caught, and how much of the server-copy workaround (section 9) real server rendering removes.
3. Record the call in a decision: stay on Python, port module by module behind the same API, or port fully.

## 20. Owner answers

All eleven were answered on 2026-11-12, and the sections above already reflect them.

| # | Question | Answer |
| --- | --- | --- |
| Q1 | Python floor | 3.12 |
| Q2 | TypeScript client generator | openapi-typescript with openapi-fetch |
| Q3 | Job queue | Postgres-backed, so no extra service |
| Q4 | Staff and members | One `auth_user` table |
| Q5 | SMS codes | Not in v1 |
| Q6 | Session limits | Members 14 days idle and 30 days total; staff 8 hours and 7 days |
| Q7 | Password minimum | 12 characters for every account (the owner's call) |
| Q8 | Repo | `C:\DEV\AI-DevKit`, GitHub repo `mechframe/mechframe` (decision 0034; public for now, decision 0011) |
| Q9 | License | Proprietary, with MIT allowed for selected modules |
| Q10 | First real site | The new Vibrant Mindz site |
| Q11 | Admin shell | Built to the Vibrant Mindz canvas Admin design, styled by tokens, with VybeSite's behavior (decision 0040, amending 0008) |

## Change log

| Date | Change |
| --- | --- |
| 2027-01-01 | **v1.31** (decision 0164): `GET /api/auth/sign-up` says who may make an account here, so the sign-up page draws no form the site would refuse: section 14.7. It adds. The kernel is `0.1.0-dev.36` |
| 2026-12-31 | **v1.30** (decision 0161, `dev plans/contracts/feeds.md`): hook 19, a file a module makes. module.json's `routes.files` lists its addresses, and `server_copy.py`'s `MADE_FILES` answers them and names the ones every public page's head tells readers of; `lifecycle.kinds` and `lifecycle.newest` say what's new, whichever module it's from; a page may say which words are its own (`Page.text`), and a preview carries them and says where its picture is from: sections 5, 6, 7 and 9. The first to use it is the module `feeds`. All of it adds. The kernel is `0.1.0-dev.35` |
| 2026-12-31 | **v1.29** (decision 0160, `dev plans/contracts/snag-list.md`): the slot `site.tools`, a tool staff use on the site's own pages, drawn by the site frame for those who hold its permission and loaded for nobody else; `kernel.device_label`, a browser in words; and the kit's icon `flag`: sections 6 and 8. The first to use them is the module `snag-list`. All of it adds. The kernel is `0.1.0-dev.34` |
| 2026-12-31 | **v1.28** (decision 0154, `dev plans/contracts/redirects.md`): hook 17, where an old address went. A module's `server_copy.py`'s `MOVED` is asked once nothing on the site answers an address; a move may leave the site (`Moved(away=True)`); `server_copy.read` says when one does; `OLD_SITE_HOSTS` sends the names a site used to have to `SITE_URL`: sections 6, 7 and 9. The first to use it is the module `redirects`. The kernel is `0.1.0-dev.33` |
| 2026-12-31 | **v1.27** (decision 0153, `dev plans/contracts/chargebacks.md`): hook 16, proof of a sale. A module's `proof.py`'s `PROOF` gives what it recorded of a sale, and `kernel.proof.about` asks every module at once, so whoever answers a buyer's bank needs none of them: sections 4, 6 and 7. The first to use it is the module `chargebacks`; shop, downloads and licensing fill it. The kernel is `0.1.0-dev.32` |
| 2026-12-31 | **v1.26** (decision 0158): the kit's `DatePicker`, a day or a time from plain choices, said in full with its time zone (section 6), with `isoOf`, `localOf` and `timeProblem`. Sixteen fields in twelve modules move to it. All of it adds: no route, answer or setting changes. The kernel is `0.1.0-dev.31` |
| 2026-12-31 | **v1.25** (decision 0157): the kit's `UploadBox`, `UploadBar` and `fileSize`, files put in every way there is and how far each has got (section 6). The four bars modules had built are gone. All of it adds: no route, answer or setting changes. The kernel is `0.1.0-dev.30` |
| 2026-12-31 | **v1.24** (decision 0156): the kit's `SortList`, rows put in order by finger, mouse or keyboard (section 6). The four lists modules had built on the browser's drag and drop, which a finger can't work, are gone. All of it adds: no route, answer or setting changes. The kernel is `0.1.0-dev.29` |
| 2026-12-31 | **v1.23** (decision 0155): the kit's `ItemPicker` and `ItemSearch`, one search over every kind of thing a place takes (section 6). The eight windows modules had built are gone. All of it adds: no route, answer or setting changes. The kernel is `0.1.0-dev.28` |
| 2026-12-31 | **v1.22** (decision 0159, `dev plans/contracts/ways-out.md`): a person's way out of the site's emails works while its module is off, by its route (`opt_out`) and its page (module.json's `routes.while_off`, the web's `whileOff`), and one email already queued is asked about once more just before it goes (`emails.py`'s `EMAIL_CHECKS`): sections 5 to 9 and 12. A notice turned off while its email waits isn't sent. All of it adds. The kernel is `0.1.0-dev.27` |
| 2026-12-30 | **v1.15** (decision 0150, `dev plans/contracts/link-check.md`): `kernel.outside`, the guard section 7 has named since v0.1 and nobody had built: a client for an address a person typed, which asks only what's on the public internet, at the very address it looked up: sections 6 and 7. The first to use it is the module `link-check`. The kernel is `0.1.0-dev.20` |
| 2026-12-30 | **v1.14** (decision 0149, `dev plans/contracts/seo.md`): a module reads the site as a visitor gets it (`server_copy.listed`, `read`, `editors` and `hidden`), a worker of its own is given the site's pages (`create_worker(site=)`), and a module may make a picture for a page with none of its own (`server_copy.py`'s `PICTURES`): sections 6, 7 and 9. The first to use it is the module `seo`. The kernel is `0.1.0-dev.19` |
| 2026-12-30 | **v1.13** (decision 0148): a site may offer light and dark, naming both themes on `<html>`, with each visitor's choice kept in their browser (section 8); one inline script of the kernel's own, allowed by its hash, on such a site alone (section 15); `ColorSchemeButton` and `useColorScheme()` (section 6); `mechframe twin` and `new --twin` (section 12), the lock's `twin` (section 13), `web/src/theme/twin.css` (section 4), and the MCP server's `offer_light_and_dark` (section 17). The theme `machined-dark` is Machined Light's dark twin. All of it adds: a site that names one theme is as it was. The kernel is `0.1.0-dev.18` |
| 2026-12-30 | **v1.12** (decision 0147): the token in each of the account's mailed links follows a `#`, where it was in the query, so no server, host or log is sent it (14.12). The older form still opens. The routes and what they take are unchanged. The kernel is `0.1.0-dev.17` |
| 2026-12-30 | **v1.11** (decision 0146, `dev plans/contracts/docs.md`): with `DEBUG` on, FastAPI's own pages of the API move from `/docs` and `/openapi.json` to `/api/kernel/docs` and `/api/kernel/openapi.json`, and `/redoc` goes, so `/docs` is a module's or the site's to use, as the module `docs` does (section 7). A live site never served them. The server copy's `h2` and `h3` take an `id`, a heading's place in its page (section 9). The kernel is `0.1.0-dev.16` |
| 2026-12-30 | **v1.10** (decision 0132, amended, `dev plans/contracts/site-updates.md`): a site that follows `main` is a test site, so a change to the design or money alone goes on it with nobody asked, and it runs each version for a day before a scheduled run takes the next (section 12) |
| 2026-12-30 | **v1.9** (decision 0145, `dev plans/contracts/mcp-server.md`): `mechframe mcp`, the MCP server: seven tools over the CLI, on a download of its own, each change planned first (section 17, which had it as "Later"); `add` brings in the modules its module requires, `--dry-run` and `--json` on `new`, `add` and `remove` too (section 12); `requirements-mcp.txt` (section 4) |
| 2026-12-30 | **v1.8** (decision 0134, `dev plans/contracts/revisions.md`): hook 15, versions and trash. A module's `revisions.py`'s `REVISIONS` keeps each save of what staff write, and holds what they delete for 30 days. Section 5's `content_types` gains `revisions`; section 6 gains `revisions`' rows, the web's `<History>` and `useTrashNote()`, and a note's `action`; section 7 gains `revisions.py` and the hooks index's row; section 8 a rule for an editor; section 10 the rules for a module; 14.11 the tables `kernel_revision` and `kernel_trash` (title, 4 to 8, 10, 14.11). All of it adds: a module that gives no source deletes for good, as it did. The kernel is `0.1.0-dev.15` |
| 2026-12-30 | **v1.7** (decision 0133, `dev plans/contracts/site-updates.md`): an upgrade joins two changes to one of the template's files when they're in places apart, and a site's own nightly update keeps the site's document where they can't be (section 12) |
| 2026-12-30 | **v1.6** (decision 0128, `dev plans/contracts/mail-log.md`): hook 14, mail watch. A module's `mail.py`'s `WATCH` hears what became of each email the site sent, tried to send or chose not to, and never its words. Section 6's email rows gain a template's `label` and `lasts`, `queue_message`'s `kind`, and the rows for `email.skipped`, `email.outcome` and what a log is built on; its jobs row says a failed email's sealed words are held while a module watches; section 7 gains `mail.py`, `EMAIL_SKIPS` and the hooks index's row (title, 4, 6, 7). All of it adds: a module that names no kind sends as it did, as `other`. The kernel is `0.1.0-dev.14` |
| 2026-12-30 | **v1.5** (decisions 0131 and 0132, `dev plans/contracts/site-updates.md`): a site's own nightly update, `.github/workflows/update.yml`, off until its owner turns it on, from the branch `released`, what a test site ran well for a day (section 12); `ahead.json`, so a site may go back a version on a database that stays ahead, and a database ahead with nothing to say so refused in words (section 10) |
| 2026-12-30 | **v1.4** (decision 0130, `dev plans/contracts/site-updates.md`): `updates.json` says what each change touches, and CI asks for an entry where one could (section 13); an upgrade says what it touches and why it should wait, `--json` for a program (section 12); a migration not marked `destructive` leaves the version before it working (section 10) |
| 2026-12-30 | **v1.3** (decision 0129, `dev plans/contracts/site-updates.md`): `mechframe upgrade <id>...` and `upgrade all`, a site's modules by the kernel's table, alone or with the kernel in one run; what the site would end up with is checked first; an upgrade never goes back; `mechframe diff` goes, since `--dry-run` says it (section 12) A site's CI holds its pins by MechFrame's own expiring list, by the same rules and until the same dates (decision 0116, amended; section 16). |
| 2026-12-29 | **v1.2** (decision 0126, `dev plans/contracts/backups.md`): hook 13, recovery. A module's `recovery.py`'s `settle(db, copied_at)` and `kernel.recovery.settle`, which makes a database put back from a copy safe to start on: jobs held as `HeldByRestore`, sessions and links ended, accounts erased since erased again. Section 6's storage row gains `list_files`, `read_range` and `put_back`, for copying a bucket's files elsewhere and back; section 7 gains the file and the hooks index's row (title, 4, 6, 7). All of it adds: a module that gives no `settle` works as it did. The kernel is `0.1.0-dev.13` |
| 2026-12-29 | **v1.1** (decision 0125): a `refs.Ref` may carry `caution`, words shown wherever the thing is offered, and `changed`, when its people last put it right (title, 6, 7). Both are optional, so a module and a site from before work as they did. The kernel is `0.1.0-dev.12` |
| 2026-12-27 | **v1.0** (decision 0091): the spec is frozen, blog, community and payments having passed the quality gate. A change that breaks it is a new major version from here, and one that adds a new minor; the kernel stays `0.1.0-dev.N` until the first site's launch, then becomes `1.0.0` (title, 13, 19) |
| 2026-12-23 | A picker's row can say the connection dropped (decision 0115, amended): section 8's `refs.upload`, a `RefUploader`'s `upload` takes a last, optional `waiting`. The kernel is `0.1.0-dev.11` |
| 2026-12-22 | pip-audit may pass an advisory that no release fixes, in a part of the package nothing here uses, with the owner's yes, while it's on the expiring allowlist `tools/pip_audit_allow.json`, for 90 days at most (decision 0116; sections 15 and 16). The first is Pillow's CVE-2026-137940, until 2027-01-15 |
| 2026-12-22 | A big file goes to the bucket in parts (decision 0115, amending 0080; `dev plans/contracts/uploads-in-parts.md`): section 6's storage row gains `begin_parts`, `signed_part`, `list_parts`, `join_parts` and `drop_parts`, and its uploads row `begin`'s `parts`, `part_links` and the web's `sendFile`; `kernel_upload` gains `parts_id` and `part_size` (`kernel_0023`, 14.11). The kernel is `0.1.0-dev.10` |
| 2026-12-20 | Continue with Discord in Discord's Blurple with its own white Symbol (decision 0112, amended; VM Website's KS12): two more required theme tokens, `color.provider.discord-fill` and `-words` (14.2). The kernel is `0.1.0-dev.9` |
| 2026-12-20 | Signing in with Apple and Microsoft set aside by the owner (decision 0114; `dev plans/contracts/k2-oauth.md`, item 13): 14.2's providers are Google, Discord and GitHub; 14.3's Apple rules stay for when it comes |
| 2026-12-20 | Signing in with GitHub (decision 0113; `dev plans/contracts/k2-oauth.md`, item 12): an OAuth app, the token asked for with the client's keys in the body; `/user`'s `id` the subject, and only the primary address of `/user/emails`, verified only when GitHub says so; its button words alone (14.2, 14.3). The kernel is `0.1.0-dev.8` |
| 2026-12-19 | Signing in with Discord (decision 0112; `dev plans/contracts/k2-oauth.md`, item 11): a provider that isn't OpenID is read from its own API with the exchange's access token; Discord's `/users/@me`, its address verified only when `verified` is true, its button words alone (14.2, 14.3). The kernel is `0.1.0-dev.7` |
| 2026-12-17 | Signing in with an outside provider, on the pages (decision 0111, `dev plans/contracts/signin-pages.md` part D; VM Website's KS1 to KS5 and KS8): the buttons on Sign in and Create an account, the Connected accounts card, a page in place of JSON for a browser refused at `/start` or `/callback`, and `POST /api/auth/step-up/recent` (14.2, 14.4). The required tokens gain `color.provider.google-fill`, `-edge` and `-words`. The kernel is `0.1.0-dev.6` |
| 2026-12-17 | Create an account's name and news box, and Send it again (decision 0104, `dev plans/contracts/signin-pages.md` parts B and C; VM Website's SI16, SI17 and SI21): the slot `auth.sign_up` (8), the event `auth.news.requested` v1 (11), the new link's wait (14.6), and what a sign-up takes and who may ask for another link (14.7). campaigns 0.1.3 fills the slot and hears the event. The kernel is `0.1.0-dev.5` |
| 2026-12-17 | A site's own parts of the sign-in pages (decision 0103, `dev plans/contracts/signin-pages.md` part A; VM Website's SI12 to SI15): `defineSite`'s `signIn: { mark, art, signUp, copyright }` (8). The kernel is `0.1.0-dev.4` |
| 2026-12-14 | Dates are in US order everywhere (decision 0107, the owner's pick): section 8's rules say so, and ESLint and `tests/test_us_dates.py` hold it (8) |
| 2026-12-12 | Invites (K2 step 10, decision 0099, `dev plans/contracts/k2-invites-and-keys.md` part A): 14.7 gains how one is sent, what it's worth, what ends it and the unconfirmed account it claims, and an invite works in every sign-up mode; 14.4's step-up list, 14.6's limits, 14.11's `auth_token` row and 14.13's tests with it. `POST /api/auth/sign-up` loses its unused `invite`. API keys (14.9) wait for the first thing that needs one |
| 2026-12-12 | A module reads accounts and roles through the kernel (decision 0105, `dev plans/contracts/kernel-people.md`): section 6 gains `people`, and `uploads.key_of`; a module's code names none of the kernel's tables, a foreign key to `auth_user` aside, held by `tests/test_private_tables.py` |
| 2026-12-11 | The kernel counts dev builds (decision 0102, `dev plans/contracts/kernel-dev-builds.md`): section 13 gains the kernel before 1.0.0, `0.1.0-dev.N` stepped by each kernel contract change, and a range's bound may be a pre-release; section 12's `mechframe check` exits 1 on a module the site's recorded kernel doesn't meet. The kernel is `0.1.0-dev.1`; community 0.2.3, downloads 0.1.7, featured 0.2.4, media 0.2.6 and shop 0.1.5 require it |
| 2026-12-11 | A module asks whether a session still counts (decision 0101, `dev plans/contracts/session-live.md`): section 6 gains `session_live(db, user_id, token_hash)`, the kernel's session rule for a module holding a session's hash. community 0.2.2's socket asks it, closing at the next tick once idle or past staff limits, and no longer reads `auth_session` |
| 2026-12-11 | A module reads its oldest job that may still run (decision 0100, `dev plans/contracts/jobs-oldest.md`): section 6's `jobs` row gains `jobs.oldest(db, name)`, queued, running or dead with its payload. downloads 0.1.6 keeps an erasure while a delivery enqueued before it may still run, not only 30 days |
| 2026-12-11 | A site's own pages in the account's pills (decision 0098; VM Website's DA16): `defineSite`'s `accountPages: [{ to, label }]`, each one of the site's member routes under `/account/`, drawn after the kernel's four in the site's order (8) |
| 2026-12-11 | `auth.user.verified` names the address it confirmed (decision 0079, `dev plans/contracts/verified-address.md`): section 11's row, version 2 `{user_id, email}`, so a listener hears which address was confirmed, not whichever the account holds when its delivery runs. downloads 0.1.5 joins a guest's purchases at it |
| 2026-12-10 | An admin page any one of several permissions opens (decision 0097, `dev plans/contracts/admin-any-permission.md`, #221's second kernel contract): section 6's front end gains `Permission` and `holds`, and `RequirePermission` takes a `Permission`; section 8's admin routes and typed slots' links take `permission: { anyOf: [...] }` of two or more different keys, the start refusing any other and a loaded link's left out with a warning, and a page that names one draws each section only for its own permission's holders. downloads 0.1.4's Marketplace › Downloads opens for either of its permissions |
| 2026-12-10 | Deleting an account, K2 step 11 (decision 0096, `dev plans/contracts/k2-lifecycle.md`): `POST /api/auth/account/delete` with step-up and a confirmed address, refused to the last owner; every session ended at the request; 14 days in which a finished sign-in cancels; then the hourly `kernel.delete_accounts` erases through hook 7 by the address, or by `privacy.by_account(id)` once it's unconfirmed (an address no form has ever taken), and deletes the row; moderation cases keep their record without the person's words; the audit log keeps a deleted account's entries until the pruning (11, 14.7, 14.10) |
| 2026-12-10 | A delete can't race a new reference (decision 0092, `dev plans/contracts/refs-delete-race.md`, #221's first kernel contract): section 6's `refs` row gains `find(..., pin=True)`, a save's shared lock on each thing it stores, and `uses(..., deleting=True)`, a delete's exclusive one, taken before the pointers are read, with `refs.LOCK_CLASS` and `refs.lock_key`, and the rule that a module giving `USES` pins and a module holding a delete locks; section 7's hooks index says so. shop 0.1.4 and featured 0.2.3 pin, media 0.2.5 and downloads 0.1.3 lock their deletes |
| 2026-12-08 | Signing in with an outside provider, K2 step 9's backend (decision 0095, `dev plans/contracts/k2-oauth.md`): the state a keyed, single-use row bound to the browser's `__Host-mf_oauth` cookie; the redirect address exactly `SITE_URL` + the callback; ID tokens signed RS256; a provider switched on by keys the owner saves (`kernel.oauth.manage`) or the host's `OAUTH_<PROVIDER>_*`; a provider one factor; no account for an address the provider hasn't verified (14.3's pre-claiming); a name kept at an identity's first use; linking and unlinking need step-up, and unlinking leaves a password, a passkey or another provider (14.2, 14.3, 14.4) |
| 2026-12-07 | The quality gate's Docs row names CI's check of the repo's modules (`tools.validate_schemas`, #227), not `mechframe check`, which never checked `MODULE.md` (decision 0094; the owner's "Reword SPEC 16") (16) |
| 2026-12-07 | A site leaves a module's account card off (decision 0093; VM Website's DA9): `defineSite`'s `leaveOff: { "account.section": [ids] }`, the named modules' account sections dropped from the Account page, their other slots kept (8) |
| 2026-12-07 | Account pages, hook 11's third part (decision 0090, `dev plans/contracts/account-pages.md`): section 6's `refs` row and section 7's hooks index gain `refs.py`'s `PAGES`, a `refs.Pages` for the page a module shows for an account, read through `refs.pages(db, ids)`; roster 0.1.4 fills it with a shown profile, so community links an Artist's name without importing roster |
| 2026-12-05 | shop 0.1.1 (decision 0089, `dev plans/contracts/marketplace.md` §2 B): section 8's slots gain `shop.order.actions`, its part given `{orderId, number, status, delivers}`, drawn by the kernel's `OrderActionParts` on shop's order panel |
| 2026-12-04 | shop 0.1.0 (decision 0087, `dev plans/contracts/marketplace.md` §2 B): section 6's events row gains `events.listeners(name)`, the modules that hear an event, so a module offers only what another acts on (shop's Delivers) |
| 2026-12-03 | payments 0.1.0 (decision 0086, `dev plans/contracts/marketplace.md` §2 A): section 7's settings and fixed names gain `schemas.py`'s `OWN_ROUTE`, the fields only a module's own routes save, refused by the Settings form as the kernel's own `own_route` is |
| 2026-12-03 | community 0.1.0, the channels (decision 0085, `dev plans/contracts/community.md`): the live socket fanned out by Postgres `LISTEN`/`NOTIFY` in place of Redis pub/sub; `moderation.FILTER_REASONS` gains `new_member` and `repeat`. Section 2's Realtime row and section 6's moderation row |
| 2026-12-02 | The kernel's Moderation queue (decision 0078, `dev plans/contracts/moderation-queue.md`): `moderation.Item`'s `what` and `author_name` and `Kind.label`, kept on the case (`kernel_0019`); the case's `what`, `author`, `reason`, `note`, `held` and `actions`; the list's `status=handled`, `order`, `counts`, `reported_before`, `oldest_open_at` and `filters`; an action's reason defaulting to the leading one; the moderators' log's `people`; the pages `/admin/moderation` and `/admin/moderation/log`, the kernel's items in a module's sidebar section, the Dashboard's Moderation card and the attention item `kernel.reports_waiting`. Section 6's moderation row |
| 2026-12-02 | Hook 9, entitlements (decision 0052, `dev plans/contracts/entitlements.md`): module.json's `grants` and a module's `entitlements.py`'s `GRANTS`, an `entitlements.Source` for each kind of thing it opens for a person; `kernel.require_access`, `entitlements.check`, `granted` and `subject_of`; `GET /api/kernel/access`; the web's `useAccess`; the start refusing a source and a manifest that disagree. Section 5's field, section 6's three backend rows and its web row, section 7's files and fixed names and the hooks index's row, and 14.8's note that entitlements aren't permissions |
| 2026-11-30 | Section 15's third-party hosts: a module may give `media-src` `blob:`, the one source that isn't an https origin, for a file the page plays itself; media 0.2.0 does (decision 0083, Codex on #188) |
| 2026-11-30 | Section 6's uploads row: `finish` answers `Landed` with the file's name the ticket signed, read back by `storage.head` (`StoredFile.filename`), for media 0.2.0's videos (decision 0083) |
| 2026-11-30 | Section 7's routes: nothing changes state on GET, except that an admin read may make, or bring up to date, the rows the site's code names through its options (decision 0077, so featured's named players exist with no seed; CodeRabbit on #186) |
| 2026-11-29 | Hook 12, the site's options (decision 0082, `dev plans/contracts/video-and-players.md` §2 C): a module's `__init__.py`'s `SITE_OPTIONS`, the type it takes, and the site's `backend/app/site/options.py`'s `OPTIONS`, given to `create_app(options=)` and every process the site starts; `kernel.site_options(id)`; the start refusing what it can't take. Section 4's layout, section 6's two backend tables, section 7's fixed names, its paragraph on the site's options and the hooks index's row |
| 2026-11-29 | Hook 11 gains uses and uploads (decision 0081, `dev plans/contracts/video-and-players.md`): `refs.py`'s `USES`, a `refs.Pointer` saying where a module that points places things, read through `refs.uses` (section 6's refs row, section 7's files and the hooks index); the web slot `refs.upload`, offers to make a thing of the module's own type from a file, which a module that points draws (section 8) |
| 2026-11-29 | Uploads straight to the bucket (decision 0080, amending 0054; `dev plans/contracts/video-and-players.md`): `kernel.uploads`' `begin`, `finish` and `cancel` and `storage.signed_put`, `head` and `peek` in section 6, the table `kernel_upload` (`kernel_0017`) in 14.11, and section 15's object storage with `connect-src` for the store's address; for media's videos of up to 500 MB |
| 2026-11-28 | The thirteenth module, `comments` (`dev plans/contracts/comments.md`, decision 0069): discussions under any module's live thing, named through item references, a guest's comment and anyone's first waiting for staff, each comment's heart reactions' `love`. Section 6 gains `refs.Ref.open`, `server_copy.Part` and `Page.thing`; section 7 `server_copy.py`'s `PARTS`; section 8 the slot `content.comments`, the kernel's `CommentParts`, and `ReactionParts`' `keys` and `small`; section 9 parts of another module's page |
| 2026-11-28 | The eleventh module, `reactions` (`dev plans/contracts/reactions.md`, decision 0068): Fire, Love and Mind blown under any module's live thing, named by its content type and id and checked through item references (hook 11), so neither module requires the other. Section 6 gains `signInFor` and `SESSION_KEY` on the web surface; section 8 gains the slot `content.reactions` and the kernel's `ReactionParts`, which a module's public page draws under its thing (blog's post page first) |
| 2026-11-25 | Hook 11, item references (decision 0072, `dev plans/contracts/featured.md`): a module's `refs.py`'s `REFS`, a tuple of `refs.Source`, gives what another module may point at; `kernel.refs`'s `types`, `find` and `pick` ask the modules that are on, so a module that points (featured) and one pointed at (discography) never require each other. Section 6 gains its row, section 7 its file and the hooks index's ninth row (decision 0052 keeps 9 and 10 for entitlements and profile tabs) |
| 2026-11-24 | The ninth module, `social`, social posting (`dev plans/contracts/social.md`, decision 0067): a published thing shared to the site's channels through Buffer from its admin page's Share card. Section 6 gains `server_copy.preview` and `search.public_document`, a public thing's link preview by its content type and id; section 8 gains the slot `content.share` and the kit's `ShareParts`, which a module's admin page draws for its content (blog's post editor first) |
| 2026-11-24 | The eighth module, `audio-player` (`dev plans/contracts/audio-player.md`, decision 0071): one player for a site's own audio that modules hand items to, one thing playing at a time, SoundCloud behind its controls in the consent category `media`, and plays counted once per listener a day with nothing kept that identifies anyone; section 6's `rate_limit` row gains `client_address` |
| 2026-11-24 | The seventh module, `discography` (`dev plans/contracts/discography.md`, decision 0070): the music library's releases, tracks, credits and streaming links, a track playing from an upload made into an MP3 stream by a job (soundfile, libsndfile under LGPL-2.1) or from a SoundCloud link; section 6's storage row and section 15's third-party hosts say the public bucket's origin joins `media-src` while it's set |
| 2026-11-23 | The account's name (decision 0061, `dev plans/contracts/account-name.md`): 14.1 says who sets `display_name` and how it's cleaned; 14.10 audits name changes without the name; 14.11 lists the display name on `auth_user` |
| 2026-11-23 | The sixth module, `campaigns` (`dev plans/contracts/campaigns.md`): the newsletter's sign-up, confirmed by email, and its emails written in Markdown, tested, scheduled and sent to each subscriber with a one-click unsubscribe; an address that bounces, complains or unsubscribes set aside for good. `email.queue_message` joins the kernel's public surface, for a message a module renders itself (decision 0062) (6) |
| 2026-11-24 | The AI's model from Anthropic's list (decision 0064, `dev plans/contracts/ai-model.md`): section 6's `ai.client` asks for the model in use, one picked in Settings → AI winning over `ANTHROPIC_MODEL`; section 7's settings gain `own_route`, a field only its own route saves |
| 2026-11-24 | Generated covers (decision 0065, `dev plans/contracts/blog-covers.md`): section 6 gains `kernel.svg` (`clean`, `png`, `Refused`), `ai.budget` for a module's AI task, `sayAi` on the web and the toast's `returnTo`; section 15 says a model's SVG is cleaned to an allowlist and only ever kept or served as a PNG |
| 2026-11-24 | The footer's first-load shift (decision 0066, `dev plans/contracts/footer-shift.md`; VM Website Dev 15's ask): section 8's site frame draws nothing after an empty `<main>`, so a first load never moves the footer |
| 2026-11-23 | The kernel's AI writing help (decision 0058, `dev plans/contracts/kernel-ai.md`): section 6's `ai.client()` is `await ai.client(db)` and its `Writer`; the key saved in Settings → AI wins over `ANTHROPIC_API_KEY`; Settings → Writing's rules and styles; Write with AI in every `MarkdownEditor`, which gains `fields`; blog 0.1.2 hands it its title, summary and search fields |
| 2026-11-22 | The fifth module, `embeds` (`dev plans/contracts/embeds.md`): a YouTube, SoundCloud, Spotify or Bandcamp link alone in its paragraph drawn as the provider's player, behind a facade until `media` is granted; the editor's Embed button; `VideoPlaylist` and `recognise` in its `public.ts` and `public.py`. Two text slots, `editor.tools` and `prose.embed`, which the kit draws through `TextPartsContext`, the kernel's own editor buttons first (decision 0060) (8) |
| 2026-11-22 | The fourth module, `contact` (`dev plans/contracts/contact.md`): the contact form at `/contact` and `ContactForm` for a site's own page; a message the bot check or the site's filters hold kept as spam and told to nobody; the Inbox's readers told of the rest through the kernel's new `notifications.notify_holders` (decision 0059), a notice to every active account holding a permission by role; a newsletter sign-up passed to `campaigns` as `contact.news.requested` (6) |
| 2026-11-22 | The third module, `blog` (`dev plans/contracts/blog.md`): posts with their categories, covers and related posts; a module's web binding imports another's `public.ts` as `@/modules/<id>/public`, mapped in the repo's and the site template's configs (decision 0057) (7) |
| 2026-11-22 | The second module, `pages` (`dev plans/contracts/pages.md`): a site's fixed pages in Markdown, in its header and footer menus; a link slot's entries may be loaded from a module's own API (`defineModule`'s `links`), and the footer's menu is the link slot `nav.footer`, which the manifest's `slots` may name (decision 0056) (6, 8) |
| 2026-11-22 | The admin and the kit to the boards (decisions 0042 and 0044, amended; VM Website Dev 08's check of media against its board, with the owner's OK, 2026-11-21 and 22): an action's icon before its words; the kit's `SearchBox`; a Needs-you item's action beside its words at 390; the required token `opacity.55`; the session's `name` on the person card; the boards' admin sections when a site gives none; the bell after the breadcrumb under 960px; media 0.1.1 drawn to its board (8) |
| 2026-11-22 | Markdown made HTML on the server, `kernel.markdown` (decision 0055, `dev plans/contracts/pages.md`): `render`, `plain` and `excerpt`; `cleaned` keeps a link's and an image's `title` and a list's `start`; the kit's `MarkdownEditor`, `Prose` and `SearchFields` (6, 8, 15) |
| 2026-11-21 | The first module, `media` (`dev plans/contracts/media.md`): the library every module picks images from, its `public.py` and `public.ts` (no section's words change but the change log) |
| 2026-11-21 | A module's routes may take a larger body than MAX_BODY_BYTES: `__init__.py`'s `BODY_LIMITS`, at most 64 MB, while it's on (decision 0054; media's uploads) (7) |
| 2026-11-21 | `mechframe upgrade kernel` writes a template file new in the site's own folders where the site has none, and names it (decision 0053, amended; VM Website's "For MechFrame" item 7: #111's `backend/app/seed.py` imports `app.site.seed`) (12) |
| 2026-11-21 | A part after the site's footer (decision 0048, amended; `dev plans/contracts/after-footer.md`; VM Website's "For MechFrame" item 6): `<AfterFooter>`, drawn after the site frame's footer while its page is open (8) |
| 2026-11-21 | Hook 8, dashboard cards (decision 0052, `dev plans/contracts/hooks.md`): `dashboard.py`'s `ATTENTION` ("Needs you" items, each naming its permission) and `SETUP` (`setup.Step(key, title, why, link, permission, done)`); `GET /api/kernel/admin/attention` with the modules' items; `GET /api/kernel/admin/setup`; the Dashboard's Set up card; the start refusing a step it can't show; the hooks index's eighth row (6, 7, 8) |
| 2026-11-21 | Hook 7, export and erase (decision 0052, `dev plans/contracts/hooks.md`): `privacy.py`'s `export_user_data(db, subject)` and `delete_user_data(db, subject)`, `privacy.Subject` `{user_id, email}`, the start refusing `data_hooks` that disagree; 14.7's export (`POST /api/auth/account/export`, the job `kernel.privacy_export`, `GET /api/auth/account/exports/{id}`, `kernel.prune_exports`) on the kernel table `kernel_export` (`kernel_0015`); `privacy.erase` for K2's step 11; the account page's "Your data"; the hooks index's seventh row (5, 6, 7, 10, 14.7, 14.11) |
| 2026-11-21 | `mechframe upgrade kernel` (decision 0053, `dev plans/contracts/mechframe-upgrade.md`): the new copy from a Git ref, the base from the lock's new `kernel.commit` (or found by its hashes), each file three ways, whole or not at all with diffs where both sides changed, `--merged`, the template's files under the same rule (12, 13) |
| 2026-11-21 | Hook 6, consent categories (decision 0052, `dev plans/contracts/hooks.md`): each `CSP` entry's third item, its category (`necessary` by default, `analytics`, `marketing` or `media`), refused at the start when it's another; `GET /api/kernel/site`'s `consent: {mode, categories}`; CONSENT_MODE (`ask` or `off`); the web's `useConsent` and `<ConsentGate>`, the choice in `__Host-mf_consent`; the CSP unchanged; the hooks index's sixth row (6, 7, 8, 9, 15) |
| 2026-11-21 | The site's own header and footer, and full-bleed pages (decision 0048, amended; `dev plans/contracts/site-frame.md`; VM Website's "For MechFrame" item 5): `defineSite`'s `header` and `footer`, drawn in the site frame in place of its own, the frame's as the fallback; `SiteAccountLinks`; a route's `bleed` (8) |
| 2026-11-21 | The kit's next two fixes (decision 0042, amended; VM Website's "For MechFrame" items 3 and 4): Vibrant Mindz's palette gains `line-4`, a field's edge on its marketplace band, and an admin field, select and text area take the gap ring on focus; the site's fields keep their outline (no section's words change) |
| 2026-11-21 | Hook 5, bot check (decision 0052, `dev plans/contracts/hooks.md`): `kernel.BotProof` on a public form's body; `bot.verify` answering `Pass()` or `Held(reason)`, a held submission kept and never dropped; the settings section `kernel.bot` and `__init__.py`'s `BOT_PROVIDER`; the kernel's `form` check, lifted from VybeSite's contact filter; the kit's `<BotFields />` and `useBotProof()`; the hooks index's fifth row (6, 7, 8) |
| 2026-11-21 | Hook 4, seed data (decision 0052, `dev plans/contracts/hooks.md`): `seed.py`'s `seed(db, ctx)`; `kernel.seed`'s `Context` and `run`, in `requires` order and the site's own last, in one transaction, audited as `kernel.seed.ran`; `python -m app.seed`, `python -m harness.seed` and `mechframe seed`, each refused unless `MECHFRAME_ALLOW_SEED=1` is in the environment; the hooks index's fourth row (4, 6, 7, 12) |
| 2026-11-21 | The kit's two fixes (decision 0042, amended; VM Website Dev 05): the required token `color.field` fills a field, a select and a text area (`themes/README.md`), and every switch takes the admin's gap ring, off as well as on (no section's words change: section 8 points at that list) |
| 2026-11-21 | Hook 3, search index (decision 0052, `dev plans/contracts/hooks.md`): module.json's `content_types[].search`; `search.py`'s `SEARCH`, a tuple of `search.Source`; `kernel.search`'s `index` and `remove` on the kernel table `kernel_search_document` (`kernel_0014`); the kernel hearing `kernel.content.published` and `.unpublished`, and its `kernel.search_reindex` job; `GET /api/kernel/search`; `SEARCH_LANGUAGE`; the hooks index's third row (5, 6, 7, 10, 14.11) |
| 2026-11-20 | Hook 2, taxonomy (decision 0052, `dev plans/contracts/hooks.md`): module.json's `vocabularies` and `content_types[].taxonomy`; `kernel.taxonomy`'s `tag`, `terms_for`, `tagged` and `untag_all` on the kernel tables `kernel_vocabulary`, `kernel_term` and `kernel_term_link` (`kernel_0013`); `GET /api/kernel/terms`, and the admin's term routes under the new `kernel.taxonomy.manage` (admin and editor); the hooks index's second row (5, 6, 7, 10) |
| 2026-11-20 | Hook 1, content lifecycle (decisions 0018 and 0052, `dev plans/contracts/hooks.md`): module.json's `content_types`; `kernel.lifecycle`, the `Publishable` mixin with its CHECK and due index, publish, schedule and unpublish, `visible`, and the kernel's `kernel.publish_due` job; the events `kernel.content.published` and `kernel.content.unpublished`; and the hooks index at the end of section 7 (5, 6, 7, 10, 11) |
| 2026-11-20 | The first owner, from the server (decision 0051, K5 contract change 9): `create-owner` prints a reset link for the owner's account, closes every way into it first, refuses any address but an owner's once there is one, and replaces the setup token at first boot (14.1) |
| 2026-11-20 | `add`, `remove` and `new --recipe` (decision 0050, K5 contract change 8): `requires` ranges and pre-releases, `add` writing `railway.ts` and running whole or not at all, `remove` keeping a module's migrations and `railway.ts` lines, and the recipe's order and settings (12) |
| 2026-11-20 | A destructive migration waits for the owner (decision 0049, K5 contract change 7): once its branch is in the database, an upgrade stops before it and names it, until `--confirm-destructive <revision>` names it back; the harness and every site share `kernel.migrate` (10) |
| 2026-11-20 | K5's site template (decision 0048, K5 contract changes 5 and 6): a site's own pages, `create_app(site=)` and `defineSite` for `mountApp({ site })`, always on and first in a tie, `site` no module's id (6, 8, 9); `load_module` (6); a site's Python runs with `backend` on the path, and `.railway/railway.ts` replaces `railway.toml` for Railway, listing every setting (4) |
| 2026-11-20 | K5's CLI and site template (decision 0047, K5 contract): the CLI copies from its own checkout; a site's exact layout; lock hashes read `\r\n` as `\n`; `advisories.json`'s entries; `check`'s exits; `add` prints the migration and test steps; `remove --drop-data`, `diff` and `upgrade` wait; the catalog's fields (4, 12, 13, 17) |
| 2026-11-19 | `auth.user.role_changed` is emitted by a grant on the admin's People, `{user_id, added, removed}`, in its transaction; every kernel event in the table is now emitted (11) |
| 2026-11-19 | K4's Settings, Features and System (decision 0046, contract change 19): the sign-up mode is the settings section `kernel.auth`, defaulting to `SIGN_UP_MODE`; module switches are audited and emit `kernel.module.enabled` and `kernel.module.disabled`; a failed job whose contents were wiped, or that nothing declares, can only be discarded (11, 12, 14.7) |
| 2026-11-19 | K4's people and roles (decision 0045, contract change 18): `auth.role.manage` (admin by default); the People list and granting roles built; the site's own roles made, changed and deleted within the permissions held; `member` is no rank (14.1, 14.8) |
| 2026-11-19 | K4's admin shell (decision 0044, contract change 17): the admin's frame and its Dashboard; `GET /api/kernel/admin/attention`; the staff's log names its people and its keep and takes several actions; `kernel.jobs.manage` (admin by default); `AdminPage`, `StatCard` and an info tone, with the required tokens `color.info` and `color.info-tint` (6, 8, 14.10) |
| 2026-11-19 | K4's sign-in and account screens (decision 0043, contract change 16): the kernel's sign-in pages and landings sit in a frame of their own; one step-up dialog answers every write refused together; the device list's answers and `GET /api/auth/security` are written down in `docs/contracts/auth-api.md` (8, 14.5) |
| 2026-11-18 | K4's UI kit (decision 0042, contract change 15): the parts in section 6's table, in `kernel/web/src/ui/` and exported from `@/kernel`; `IconName` is the kit's set; the required tokens gain `color.border-control`, the four pill tints and the admin's five focus shadows (`themes/README.md`); `ScrollMemory` takes over from React Router's scroll restoration (6, 16) |
| 2026-11-18 | K4's themes (decision 0042): `themes/machined-light` and `themes/vibrant-mindz` on the kernel's required tokens (`themes/README.md`), made by `python -m tools.themes`; tokens are `--mf-*` on `[data-theme="<name>"]` alone; the colour rule is ESLint's for TypeScript and a test for CSS, in place of Stylelint (8, 16) |
| 2026-11-18 | K4's app shell (decision 0042): `mountApp` with a data router, `useSession`, the guards, typed slots with `useSlot` and `SlotOutlet`, `useSite`, `useModuleEnabled` and `<Seo>`; the kernel's own pages listed in `kernel.json` and kept in code by the router and the server, each the shell with noindex, and a module route that takes one under its first segment refused; `GET /api/kernel/site`; the server's words hidden by `@media (scripting: enabled)` until React replaces them, shown after 3 s regardless; the parity test in Playwright (8, 9) |
| 2026-11-18 | K4 starts (decision 0042): every route declares its answer as an `Answer` model that refuses unnamed keys, checked on the way out; `kernel/openapi.json` is committed with each module's, its errors documented as problems; the web kernel's client (`api`, `useApiQuery`, `useApiMutation`, `createApiClient`, `ApiProblem`) is typed by the types generated from it (4, 6, 7, 18) |
| 2026-11-18 | AI DevKit is renamed MechFrame throughout: prose, the planned CLI (`mechframe`, also `mf`), the lock file `mechframe.lock.json`, the npm names (`@mechframe/kernel`, `@mechframe/harness-web`), the cookies `__Host-mf_session` and `__Host-mf_device`, the API key prefix `mf_live_` / `mf_test_`, problem types `urn:mechframe:problem:`, the `MECHFRAME_*` variables, the skills `mechframe-*` and the repo `mechframe/mechframe`; the Python import stays `kernel`, and earlier change-log lines keep the old name (every section; decision 0034) |
| 2026-11-17 | npm audit may pass an advisory that has no fixed version and reaches only the build and test tools, while it's on the expiring allowlist `tools/npm_audit_allow.json` with its reason, for 90 days at most; CI runs `python -m tools.npm_audit` in place of `npm audit --audit-level=low` (16, decision 0015) |
| 2026-11-17 | Public rendering: a module's `server_copy.py` sets `PAGES`, whose `page(db, path, params)` answers each address its `routes.public` patterns match with the page's head, words and JSON-LD in one call (or a move, or None for a 404), and `sitemap(db)` lists its pages; the most fixed segments win and ties are refused at start; the kernel serves the built web app from `WEB_DIST` with its path and cache rules, answers member and admin pages with a noindex shell and any other address with a real 404, and writes `sitemap.xml`, `robots.txt` (AI crawlers allowed unless the site refuses them) and `llms.txt`; the site's identity is the settings section `kernel.site`; nh3 cleans the words (6, 7, 9; decision 0041) |
| 2026-11-17 | The admin shell is built to the Vibrant Mindz canvas Admin design, styled by theme tokens, for every site: only its generic parts in the kernel, checked in the site's dark theme and Machined Light (8, 20, Q11; decision 0040, amending 0008) |
| 2026-11-17 | Kernel moderation: modules declare what can be reported in `moderation.py` (`@moderation.kind`, which describes the thing and hides or deletes it); `moderation.report` keeps one open case per thing with the excerpt as first reported, at `POST /api/kernel/moderation/reports` for verified accounts, 20 an hour; word and link filters (`screen`, `hold`) hold text and never drop it; staff with `kernel.moderation.act` dismiss, hide, delete or time out (an hour to 30 days, `auth_user.timed_out_until`, `moderation.can_post`), and a ban suspends the account, which also needs `auth.user.suspend`; suspension and restore at `POST /api/auth/admin/users/{id}/suspend` and `/restore`, emitting `auth.user.suspended` and the new `auth.user.restored`; the author is told why, never by whom; moderators read their slice of the audit log (6, 7, 11, 14.7, 14.10, 14.11, decision 0039) |
| 2026-11-17 | Kernel notifications: `notifications.notify(db, user_id, key, context, link=)` writes a notice and queues its email in the caller's transaction, each by the person's choice for that key, else module.json's default; each key needs an email template of its name; email only to an active account with a verified address; every notice email has a footer and one-click unsubscribe (RFC 8058) for that key alone; notices are kept 90 days after they're read and a year at most; security emails are never notices (6, 14.6, decision 0038) |
| 2026-11-17 | Kernel audit: one append-only log, auth's `auth_audit_event` renamed `kernel_audit_event` with a target; `audit.record(db, action, actor=, ...)` adds an entry to the caller's transaction, refusing a kernel action it doesn't know, an owner that isn't installed, a secret or an address in its details; staff read it at `GET /api/kernel/admin/audit` (`auth.audit.read`), each person their own at `GET /api/auth/activity`; entries go after `AUDIT_KEEP_DAYS` (365); a trigger refuses changes and deletes but the pruning's (6, 14.10, 14.11, decision 0037) |
| 2026-11-17 | Kernel events: `events.emit(db, name, payload)` takes the caller's session first and a payload declared with `@events.payload(name, v=)`; `@events.on(event, name)` names its listener's job; deliveries are jobs written at emit, so there is no `kernel_event_outbox` and no dispatcher of its own; 8 tries, then the delivery is the dead-letter entry; the kernel emits `auth.user.created`, `auth.user.verified`, `auth.user.deleted` and `kernel.settings.changed` (6, 11, decision 0036) |
| 2026-11-16 | Kernel jobs: `jobs.enqueue` takes the caller's session first and adds `key` and `sealed`; handlers are declared with `@jobs.handler` and `@jobs.scheduled(cron, name)` in a module's `jobs.py`; jobs run at least once with backoff and leases; the worker runs in the web process unless a site runs its own; the kernel's mails go through the queue; unverified accounts are removed hourly 7 days after their address was set (`auth_user.email_set_at`, so an email change's undo restarts the clock), staff never (2, 6, 14.7, 14.11, decision 0035) |
| 2026-11-16 | The kernel's own mails (sign-in codes, verification, resets, security notices) are `kernel.*` email templates a site may reword, word for word what they said before (6, decision 0033) |
| 2026-11-16 | Kernel email: `email.send` renders a template a module declares in `emails.py` (`EMAILS`, named `<id>.<name>`), which a site may reword with the same placeholders; the adapter is SMTP whenever `SMTP_HOST` is set, and Resend's HTTPS API only where the host blocks SMTP (`RESEND_API_KEY` alone) (2, 4, 6, 7, decision 0033) |
| 2026-11-16 | Kernel storage: a private bucket reached only through signed links (5 minutes unless asked, 6 hours at most, always a download) and an optional public bucket at its own address; a provider's file under an unguessable key in the public bucket, deleted with its job; inline only for five raster image types whose bytes match; the API adds `download`, `delete` and `public_url` (6, 15, decision 0032) |
| 2026-11-16 | The kernel declares `kernel.moderation.act`, granted to admin and editor, for acting on moderation reports; 14.1 says outright that a custom role is staff (6, 14.1, decision 0031) |
| 2026-11-16 | The mail for an added passkey or TOTP carries a 7-day undo link that removes that factor, ends every session and voids every live way in, and outlives resets and other undos (`POST /api/auth/second-factor/undo`; 14.6, 14.7, 14.11, decision 0030) |
| 2026-11-16 | Passkeys: registration bound to its session, sign-in with a passkey alone for everyone (no second-factor step), a passkey as the second factor and at step-up through start routes, a list and renaming, every removal a second-factor reset, up to 20 per account, and their limits (14.2, 14.4, 14.5, 14.6, decision 0028) |
| 2026-11-15 | Removing a confirmed TOTP is a second-factor reset that ends every other session (the owner's answer) and voids its recovery codes; new recovery codes need a confirmed TOTP and are mailed; sign-in's second factor and step-up by TOTP lock the account first (14.4, 14.5, 14.6, decision 0027) |
| 2026-11-15 | TOTP setup needs a verified address and refuses while a confirmed TOTP exists; confirming uses up its code, gives 10 new recovery codes, counts a wrong code as a failed step-up, and gives way to a reset (14.4, 14.6, decision 0026) |
| 2026-11-14 | A password change keeps its own session with a fresh device cookie, ends every other, counts a wrong current password as a failed step-up, and gives way to a reset (14.5, 14.6, decision 0025) |
| 2026-11-14 | Email change: a 24-hour confirm link to the new address, a 7-day undo link to the old one that ends every session and survives later changes, a notice for an address that has an account, and its limits (14.6, 14.7, decision 0024) |
| 2026-11-14 | A signed-in account can ask for a new verification link (`POST /api/auth/verify-email/resend`), limited per account, the last link voided, 409 once verified (14.6, 14.7, decision 0023) |
| 2026-11-14 | A reset goes to staff too, keeps one link live with the 60-second wait, leaves the link working after a refused password, ends every earlier way in, clears the address's failed sign-ins, marks the address verified, and takes the answer floor; a code sign-in leaves verification alone (14.6, 14.7, decision 0022) |
| 2026-11-14 | An email code or link replaces the password, so a second factor still follows; one code and link are live per account, and the account is checked again at use; a code ask and a try answer no sooner than 0.2 seconds (14.2, 14.6, decision 0021) |
| 2026-11-14 | A 32-byte one-time token is keyed over its purpose and value, its owner and address kept beside it; codes keep the owner in the hash (14.12, decision 0012, amended) |
| 2026-11-14 | Sign-up is closed until a site opens it (`SIGN_UP_MODE`), invite-only takes no sign-ups until invites exist, the verification link lasts 24 hours for the address it was sent to, and sign-up mail is limited per address (14.6, 14.7, decision 0020) |
| 2026-11-13 | Sign-in's growing waits are rate-limit tiers on real time (5 in 15 minutes, 10 in an hour, 20 in a day), and second-factor failures are limited per account too, 10 an hour (14.6, decision 0019) |
| 2026-11-13 | This file is the only copy of the spec: the claude.ai doc is retired, frozen as of 2026-11-12 (decision 0017; header) |
| 2026-11-12 | Section 4's module layout is the template's: `__init__.py` listed, no `routes.tsx` (decision 0016) |
| 2026-11-12 | `kernel/kernel.json` declares the kernel's permissions (14.8, decision 0016) |
| 2026-11-12 | The spec says what the code does (audit F23, F24): section 5's manifest `settings` defers to the `Settings` model; section 6 lists the names built and when the rest arrive, with a table for sites; section 7 gives the discovery names, the problem `type` and the secret-field rules; section 15 lists the seven CSP directives a module may open (decisions 0009 and 0016) |
| 2026-11-12 | Section 16 says when CI runs and which rows start in K4 (decision 0015) |
| 2026-11-12 | The module switches are cached per process for `MODULES_CACHE_SECONDS`, shared by `require_module` and the CSP (decision 0009, amended; section 12) |
| 2026-11-12 | Password hashing is bounded: its own pool, 503 `kernel.busy`, parameters from the config, one verify for a missing account (decision 0014; 14, 14.6) |
| 2026-11-12 | Auth rules from the audit (decision 0013): who can grant what (14.1), no pre-claiming an address (14.3), confirmed second factors only (14.4), `role_version` and known devices (14.5), the step-up limit, 429 answers, normalized keys, sign-up notices and which clock limits read (14.6), override precedence (14.8), API keys follow their creator (14.9) |
| 2026-11-12 | One-time tokens, codes and recovery codes are kept as keyed hashes; sign-in codes aren't unique by hash; sessions keep the user agent; every foreign key is indexed (decision 0012; 14.2, 14.4, 14.11, 14.12) |
| 2026-11-12 | The repo is public for now, the code still proprietary (decision 0011); the client folder's name and the inventory moved out of git |
| 2026-11-12 | 14.13 points to the auth HTTP contract (`docs/contracts/auth-api.md`) and the harness's test support (decision 0010) |
| 2026-11-12 | K1 conventions (decision 0009): `settings.for_module` takes the session; secret settings are `SecretStr` fields; problem types are `urn:devkit:problem:<code>`; ENCRYPTION_KEYS rotates with MultiFernet; module CSP hosts are https origins in a fixed set of directives |
| 2026-11-12 | A module's Python package and table prefix use the id with hyphens turned into underscores; the manifest example gains `notifications`; JSON Schemas for the manifest, recipe and lock file added in `schema/` |
| 2026-11-12 | From the Vibrant Mindz module plan: the kernel gains `notifications` and `moderation`; modules may share UI through `web/public.ts`; object-storage and third-party-host rules; the manifest gains `notifications` |
| 2026-11-12 | Owner answers to Q1–Q11 applied (section 20) |
| 2026-11-12 | First draft |
