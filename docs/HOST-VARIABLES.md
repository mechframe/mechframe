# Host variables: the guidebook

Every variable a site built with MechFrame reads from its host, and what each module
needs, so a site can go live on Railway or another host without guessing. On Railway
they're the web service's **Variables**; elsewhere, the host's environment variables.
Locally, the site's `.env` holds the kernel's (copy `.env.example`). `.env` feeds only
the kernel's settings: a variable marked **Environment only** (each module's own, and
the server's) is read from the process's environment, so for a local run export it in
the shell before starting the app (`$env:NAME = "value"` in PowerShell). On a host
every variable is in the environment, so there it makes no difference.

> Made by `python -m tools.host_variables` from the kernel's settings
> (`kernel/backend/kernel/config.py`), each module's `module.json` and the site
> template's `.railway/railway.ts`. Don't edit it by hand: change those and run the
> tool. `tests/test_host_variables.py` fails while it's stale, and when the code reads
> a variable this page doesn't list.

**Never commit a value.** Secrets are typed into the host by the site's owner, never
written into `.env.example`, `railway.ts` or chat.

## What "Needed" means

| Needed | Meaning |
| --- | --- |
| Required | The site won't start without it outside `DEBUG`, or can't reach its database. |
| Recommended | It starts without it, but works badly: set it. |
| For mail, For storage, For the AI, For error reports | Needed only for that feature; each group says which go together. |
| Optional | A behaviour with a sensible default. |
| Tuning | A default to change only with a reason. |
| The host gives it | Railway (and most hosts) set it; you don't. |
| Secret | Typed into the host only, never committed or pasted into chat. |
| Environment only | Read from the process's environment, never `.env`: export it for a local run. |

## Putting a site on Railway, step by step

1. **Make the site and add its modules:** `mechframe new <dir> --name "<site name>"`, then
   `mechframe add <id> --site <dir>` for each module. Each `add` lists the module's
   variables in the site's `.env.example` and `.railway/railway.ts`.
2. **Apply Railway as code** from the site's folder: `npm ci`, `railway init --name <project>`
   (or `railway link`), `railway config plan`, then `railway config apply`. This makes the
   `web` service and its `postgres`, and sets every variable marked "Set" or "Railway's
   Postgres" below. A variable on `web` that `railway.ts` doesn't list is deleted by the
   next apply: add new ones to the file first. The site's `README.md` ("Deploying") has
   the rest, Windows included.
3. **Connect `web` to the site's repo** (Settings → Source) and type the three it can't
   start without into its Variables: `SITE_URL`, `SECRET_KEY` and `ENCRYPTION_KEYS`.
4. **Turn on each feature the site uses:** mail, storage, the AI and error reports. Each
   group below says which variables go together; one set in part stops the start and
   names what's missing.
5. **Type each module's own variables** (its section below).
6. **Deploy.** Migrations run before the new deploy takes traffic, and Railway checks
   `/api/kernel/health`. Then make the first owner in the service's shell (`railway ssh`,
   then `python -m app.owner <email>`), and fill each module's admin settings.

## On another host

The same variables, with what Railway did for you done by hand:

- **`DATABASE_URL`:** your Postgres 16+, with a role that owns the site's database.
- **`PORT`:** most hosts give it; otherwise the server listens on 8000.
- **`CLIENT_IP_HEADER` and `FORWARDED_ALLOW_IPS`:** the header your edge writes the
  visitor's address into, and the addresses that edge connects from (`*` only when the
  edge is the only way in).
- **Migrations before traffic:** run `python -m app.migrations upgrade` before each new
  version starts, and stop the deploy if it fails.
- **The health check:** `/api/kernel/health`.

## The kernel's variables

### The site itself

Every site sets these. Outside `DEBUG`, the site refuses to start while `SITE_URL`, `SECRET_KEY` or `ENCRYPTION_KEYS` is missing, short or a placeholder, and says which.

| Variable | Needed | Default | On Railway | What it's for |
| --- | --- | --- | --- | --- |
| `SITE_URL` | Required | `http://localhost:8000` | You type it | The site's own address, such as `https://www.example.org`: links in mail, the sitemap and the same-origin check use it. Outside `DEBUG` it must be https and not a placeholder or local address. |
| `SECRET_KEY` | Required · Secret | blank | You type it | Signs links in mail and other signed values: at least 43 random characters. Make one with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Changing it voids every link already sent. |
| `ENCRYPTION_KEYS` | Required · Secret | blank | You type it | Fernet keys, comma-separated, newest first: stored secrets (provider keys, authenticator secrets, newsletter links) are sealed with the first and opened with any. Make one with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. To rotate, put a new key in front and keep the old one behind it: what the old key sealed opens only while it's listed, so removing it makes that unreadable. |
| `DATABASE_URL` | Required · Secret | a local database (development only) | Railway's Postgres | The Postgres 16+ database, as `postgresql://user:password@host:port/name`. On Railway it's a reference to the `postgres` service beside the site. |
| `SITE_NAME` | Recommended | `MechFrame site` | Set by `mechframe new` | The site's name, in titles, mail and the admin. `mechframe new` writes it into `railway.ts`. |
| `DEBUG` | Optional | `false` | Set: `false` | `true` only for local development: it skips the start's safety checks and loosens same-origin rules. Never `true` on a live host. |
| `MODULES` | Optional | `*` | Set: `*` | The modules this deploy may use, comma-separated, or `*` for every module the site has. A name the site doesn't have stops the start, so a typo never leaves a module off silently. The admin can still switch any of them off at runtime. |
| `WEB_DIST` | Optional | blank | Set by the Dockerfile | The built web app's folder, whose `index.html` every public address answers with. The site's Dockerfile sets it (`/app/web/dist`); blank serves the kernel's minimal page with no scripts. |

### Behind the host's edge

How the site sits behind Railway's proxy (or another host's), and what it tells browsers and search engines.

| Variable | Needed | Default | On Railway | What it's for |
| --- | --- | --- | --- | --- |
| `CLIENT_IP_HEADER` | Recommended | blank | Set: `X-Real-IP` | The one header the host's edge writes the visitor's address into: `X-Real-IP` on Railway, `Fly-Client-IP` on Fly.io, `CF-Connecting-IP` behind Cloudflare. Blank, every visitor counts as the edge's address, so they all share one rate limit (the start warns). Blank for local runs with no proxy. |
| `CORS_ORIGINS` | Optional | blank | Only if you change it | Other sites allowed to call this one's API from a browser, comma-separated. Blank for none, which suits a site whose web app it serves itself. |
| `HSTS_MAX_AGE` | Optional | `0` | Only if you change it | Strict-Transport-Security's max-age, in seconds. `0` sends none. Set `31536000` once the domain is settled and every part of it is on https. |
| `ROBOTS_NOINDEX` | Optional | `false` | Only if you change it | `true` on a copy no search engine should list, such as staging. Never on the live site. |
| `OLD_SITE_HOSTS` | Optional | blank | Only if you change it | Other names the site used to have, a comma between each: `old.example.com`. Every address there goes to the same one at SITE_URL, but for webhooks, which are answered where they're sent. Point the name at the host too, or nobody reaches it. |
| `HEALTH_SHOWS_BUILD` | Optional | `false` | Only if you change it | `true` on a test site that releases wait on: its health check says which commit of MechFrame it was made from, and how long it has been up. |
| `MAX_BODY_BYTES` | Tuning | `1048576` | Only if you change it | The largest request body accepted, in bytes; larger is 413. Uploads go to storage and aren't held to it. At least 1024. |
| `PORT` | The host gives it · Environment only | `8000` | Railway gives it | The port the site listens on. Railway and most hosts give it; the Dockerfile falls back to `8000`. |
| `FORWARDED_ALLOW_IPS` | Recommended · Environment only | `127.0.0.1` | Set: `*` | Whose `X-Forwarded-*` headers the server trusts, for the request's scheme and the visitor's address. `*` on Railway, whose edge has no fixed addresses and is the only way in; the edge's addresses on a host where they're known; `127.0.0.1` locally. |

### Accounts and passwords

Who may make an account, and how hard each password is hashed.

| Variable | Needed | Default | On Railway | What it's for |
| --- | --- | --- | --- | --- |
| `SIGN_UP_MODE` | Optional | `closed` | Only if you change it | Who may make an account: `open`, `invite` or `closed`. It's only the first value: once the site is up, Admin → Settings holds it. One of `open`, `invite` or `closed`. |
| `ARGON2_MEMORY_KIB` | Tuning | `65536` | Only if you change it | The memory each password hash uses, in KiB; never below OWASP's 19 MiB. Raise it where the host has memory to spare. At least 19456. |
| `ARGON2_TIME_COST` | Tuning | `3` | Only if you change it | Passes over that memory for each hash. At least 2. |
| `ARGON2_LANES` | Tuning | `4` | Only if you change it | Lanes (parallelism) in each hash. At least 1. |
| `ARGON2_CONCURRENCY` | Tuning | `4` | Only if you change it | How many hashes run at once; each holds `ARGON2_MEMORY_KIB` while it runs. At least 1. |
| `OAUTH_GOOGLE_CLIENT_ID` | Optional | blank | Only if you change it | The client id of the owner's Google app, for Sign in with Google. With its secret, the sign-in page offers Google; a pair the owner saves in Settings → Sign-in wins over these. Register the redirect address that page shows. |
| `OAUTH_GOOGLE_CLIENT_SECRET` | Optional · Secret | blank | Only if you change it | The Google app's client secret, beside `OAUTH_GOOGLE_CLIENT_ID`. |
| `OAUTH_DISCORD_CLIENT_ID` | Optional | blank | Only if you change it | The client id of the owner's Discord app, for Continue with Discord (decision 0112). With its secret, the sign-in page offers Discord; a pair the owner saves in Settings → Sign-in wins over these. Add the redirect address that page shows to the app's OAuth2 redirects. |
| `OAUTH_DISCORD_CLIENT_SECRET` | Optional · Secret | blank | Only if you change it | The Discord app's client secret, beside `OAUTH_DISCORD_CLIENT_ID`. |
| `OAUTH_GITHUB_CLIENT_ID` | Optional | blank | Only if you change it | The client id of the owner's GitHub OAuth app, for Continue with GitHub (decision 0113). With its secret, the sign-in page offers GitHub; a pair the owner saves in Settings → Sign-in wins over these. The app's Authorization callback URL is the redirect address that page shows. |
| `OAUTH_GITHUB_CLIENT_SECRET` | Optional · Secret | blank | Only if you change it | The GitHub app's client secret, beside `OAUTH_GITHUB_CLIENT_ID`. |

### Mail

Nothing set sends nothing (sign-in links and notices are only logged). Set in part, the site refuses to start. SMTP comes first: with `SMTP_HOST` set, mail goes through any provider's SMTP. Only on a host that blocks outbound SMTP, such as Railway's Hobby plan, leave `SMTP_HOST` blank and set `RESEND_API_KEY`.

| Variable | Needed | Default | On Railway | What it's for |
| --- | --- | --- | --- | --- |
| `MAIL_FROM` | For mail | blank | You type it | The one bare address every mail comes from, such as `hello@example.org`: no name or angle brackets. Required once SMTP or Resend is set. |
| `MAIL_FROM_NAME` | Optional | blank | Only if you change it | The name shown beside `MAIL_FROM`; `SITE_NAME` while blank. |
| `SMTP_HOST` | For mail | blank | You type it | The mail provider's SMTP server. Setting it chooses SMTP. |
| `SMTP_PORT` | For mail | `587` | You type it | `465` for implicit TLS, `587` (or any other) for STARTTLS. 1 to 65535. |
| `SMTP_USERNAME` | For mail | blank | You type it | The SMTP login, usually the sending mailbox. Set with `SMTP_PASSWORD` or neither. |
| `SMTP_PASSWORD` | For mail · Secret | blank | You type it | The SMTP login's password. |
| `RESEND_API_KEY` | For mail · Secret | blank | You type it | Resend's API key, only on a host that blocks outbound SMTP, with `SMTP_HOST` blank. With both set, SMTP wins. |

### Storage

An S3-compatible store, Cloudflare R2 on a live site. All blank: storage is off, and media's uploads answer 503. Set in part, the site refuses to start: the four private ones go together, and the public pair together.

| Variable | Needed | Default | On Railway | What it's for |
| --- | --- | --- | --- | --- |
| `STORAGE_ENDPOINT_URL` | For storage | blank | You type it | The store's endpoint: on R2, `https://<account>.r2.cloudflarestorage.com` (a bucket pasted onto it is dropped). |
| `STORAGE_ACCESS_KEY_ID` | For storage | blank | You type it | The access key's ID (R2: an API token's S3 access key ID). |
| `STORAGE_SECRET_ACCESS_KEY` | For storage · Secret | blank | You type it | The access key's secret. |
| `STORAGE_BUCKET` | For storage | blank | You type it | The private bucket: its files are reached only through signed links. |
| `STORAGE_PUBLIC_BUCKET` | For storage | blank | You type it | The public bucket, served to anyone at `STORAGE_PUBLIC_URL`: media's images and discography's stream files live here. Never the same bucket as `STORAGE_BUCKET`. Set with `STORAGE_PUBLIC_URL` or neither. |
| `STORAGE_PUBLIC_URL` | For storage | blank | You type it | The public bucket's address (R2: its custom domain), https outside `DEBUG`. While it's set, the pages' `media-src` allows it, so a stream file plays (decision 0070). |
| `STORAGE_REGION` | Tuning | `auto` | Only if you change it | The store's region; R2 takes `auto`. |
| `STORAGE_MAX_BYTES` | Tuning | `2147483648` | Only if you change it | The largest file the kernel stores, in bytes. At least 1. |

### Background jobs

The jobs worker sends mail, publishes what's scheduled and runs each module's jobs. By default it runs inside the web process: one service.

| Variable | Needed | Default | On Railway | What it's for |
| --- | --- | --- | --- | --- |
| `JOBS_IN_WEB` | Optional | `true` | Set: `true` | `true` runs the worker inside the web process. A site that runs its own worker service (`python -m app.worker`, for heavy jobs) sets `false` on the web service. |
| `JOBS_CONCURRENCY` | Tuning | `4` | Only if you change it | How many jobs one worker runs at once. 1 to 32. |
| `JOBS_POLL_SECONDS` | Tuning | `1.0` | Only if you change it | How often a worker looks for due jobs. 0.1 to 60. |
| `JOBS_DRAIN_SECONDS` | Tuning | `20.0` | Only if you change it | On a redeploy, how long running jobs get to finish before they're left to their leases and run again later. 0 to 600. |

### The AI's writing help

Write with AI in every editor. A key an admin saves in Settings → AI wins over the host's; with neither, no AI shows.

| Variable | Needed | Default | On Railway | What it's for |
| --- | --- | --- | --- | --- |
| `ANTHROPIC_API_KEY` | For the AI · Secret | blank | You type it | The Anthropic API key Write with AI uses, from the Anthropic console. Blank keeps the AI off until an admin saves a key in Settings → AI, which wins over this one. |
| `ANTHROPIC_MODEL` | Optional | `claude-opus-5-5` | Only if you change it | The model every writing task asks for, until an admin saves one in Settings → AI. |
| `AI_RATE_LIMIT` | Optional | `20/1h` | Only if you change it | The AI calls one person may make, every button sharing it: a count, then a period (`s`, `m`, `h` or `d`). |

### Search, consent and the audit log

How site search reads words, what waits for a visitor's consent, and how long the audit log keeps its entries.

| Variable | Needed | Default | On Railway | What it's for |
| --- | --- | --- | --- | --- |
| `SEARCH_LANGUAGE` | Optional | `english` | Only if you change it | The language site search reads words in (`simple` stems nothing). After changing it, run the job `kernel.search_reindex` once. One of 29 values, such as `arabic`, `armenian`, `basque`, `catalan` or `danish`. |
| `CONSENT_MODE` | Optional | `ask` | Only if you change it | `ask` holds a script or player a module puts in a category other than `necessary` (analytics, marketing, media) until the visitor allows it; `off` loads everything at once, for a site with nothing to ask. One of `ask` or `off`. |
| `AUDIT_KEEP_DAYS` | Optional | `365` | Only if you change it | Days an audit-log entry is kept before the nightly prune removes it. At least 30. |

### Rate limits

Every form and sign-in is rate-limited per visitor, by the address `CLIENT_IP_HEADER` names.

| Variable | Needed | Default | On Railway | What it's for |
| --- | --- | --- | --- | --- |
| `RATE_LIMIT_ENABLED` | Tuning | `true` | Only if you change it | `false` turns every rate limit off: for tests, never a live site. |
| `RATE_LIMIT_STORAGE` | Tuning | `memory://` | Only if you change it | Where the counts live: `memory://` for one process; a `redis://` address once the site runs more than one. |

### Errors and logs

Error reports go to Sentry once `SENTRY_DSN` is set; logs go to the host's log view.

| Variable | Needed | Default | On Railway | What it's for |
| --- | --- | --- | --- | --- |
| `SENTRY_DSN` | For error reports | blank | You type it | Sentry's DSN for the project that collects this site's errors. Blank sends none. |
| `SENTRY_ENVIRONMENT` | Optional | blank | Only if you change it | The environment Sentry files errors under; `production` while blank. |
| `LOG_FORMAT` | Optional | `json` | Set: `json` | `json` for the host's log view, `text` for reading locally. One of `json` or `text`. |
| `LOG_LEVEL` | Optional | `INFO` | Only if you change it | The least severe level logged. One of `DEBUG`, `INFO`, `WARNING` or `ERROR`. |
| `RAILWAY_GIT_COMMIT_SHA` | The host gives it · Environment only | none | Railway gives it | The deployed commit, which Railway gives each deploy: Sentry files errors under it as the release. |

### Database and process tuning

The kernel's defaults suit a small site on one service. Change these only with a reason.

| Variable | Needed | Default | On Railway | What it's for |
| --- | --- | --- | --- | --- |
| `DB_POOL_SIZE` | Tuning | `5` | Only if you change it | Database connections each process keeps open. At least 1. |
| `DB_MAX_OVERFLOW` | Tuning | `10` | Only if you change it | Extra connections a busy process may open beyond the pool. |
| `MODULES_CACHE_SECONDS` | Tuning | `5.0` | Only if you change it | How long each process trusts the list of modules switched off in the admin; `0` reads it on every request. 0 to 60. |

## The modules' variables

Each module's own host variables, from its `module.json`, and the settings its admin page holds. A planned module's are as its scaffold has them so far; they grow as it's built.

### `audio-player` 0.1.4 (experimental)

One player for the site's own audio: waveforms, a queue, one thing at a time, and plays counted with no personal data.

No host variables of its own.

Set in the site's admin (Admin → Settings), not on the host:

| Setting | Type | Default | What it's for |
| --- | --- | --- | --- |
| `autoplay_next` | bool | `true` | Play the next track in the queue when one ends |
| `count_after_seconds` | int | `30` | Seconds really heard before a play counts, from 5 to 120 (or the whole of a shorter track) |

### `backups` 0.1.4 (experimental)

Copies the database and files to a second store each night, encrypted, and tests every week that they restore.

| Variable | Needed | On Railway | What it's for |
| --- | --- | --- | --- |
| `BACKUPS_ENDPOINT_URL` | Optional · Environment only | You type it (`mechframe add` lists it) | The second store's S3 address, with another company than the site's files; backups are off until all six but the region are set |
| `BACKUPS_REGION` | Optional · Environment only | You type it (`mechframe add` lists it) | The second store's region, as its provider writes it; auto when blank |
| `BACKUPS_BUCKET` | Optional · Environment only | You type it (`mechframe add` lists it) | The bucket the copies go in, private and used for nothing else; the site won't start on one of its own |
| `BACKUPS_ACCESS_KEY_ID` | Optional · Environment only | You type it (`mechframe add` lists it) | A key for that bucket alone, able to read, write, list and delete |
| `BACKUPS_SECRET_ACCESS_KEY` | Optional · Secret · Environment only | You type it (`mechframe add` lists it) | That key's secret half |
| `BACKUPS_KEY` | Optional · Secret · Environment only | You type it (`mechframe add` lists it) | What the copies are encrypted with: made by python -m backups key, and kept somewhere besides the host, since no copy opens without it |

Set in the site's admin (Admin → Settings), not on the host:

| Setting | Type | Default | What it's for |
| --- | --- | --- | --- |
| `daily` | int | `7` | How many days' copies are kept, one a day |
| `weekly` | int | `4` | How many weeks' copies are kept, one a week |
| `monthly` | int | `3` | How many months' copies are kept, one a month |
| `files_days` | int | `30` | How many days a file's copy stays after the site deleted or replaced the file |
| `test_max_mb` | int | `2048` | The largest database the weekly test restores, in MB: a test needs that much room again |

### `blog` 0.1.20 (stable)

Dated posts in Markdown, with categories, scheduling, related posts and a cover from media or the AI.

No host variables of its own.

**From the kernel:** Covers come from media, so storage too; Write with AI needs `ANTHROPIC_API_KEY` or a key saved in Settings → AI.

### `campaigns` 0.1.14 (experimental)

The site's newsletter: sign-ups confirmed by email, emails sent with one-click unsubscribe, bounces set aside.

| Variable | Needed | On Railway | What it's for |
| --- | --- | --- | --- |
| `CAMPAIGNS_BOUNCE_IMAP_HOST` | Optional · Environment only | You type it (`mechframe add` lists it) | The bounce mailbox's IMAP host, such as mail.example.com or mail.example.com:993; with the next two, bounces are read every 15 minutes |
| `CAMPAIGNS_BOUNCE_IMAP_USERNAME` | Optional · Environment only | You type it (`mechframe add` lists it) | The bounce mailbox's login: on Spacemail and most mailbox hosts, the sending mailbox itself |
| `CAMPAIGNS_BOUNCE_IMAP_PASSWORD` | Optional · Secret · Environment only | You type it (`mechframe add` lists it) | The bounce mailbox's password, typed into the host's variables by the owner |
| `CAMPAIGNS_BOUNCE_IMAP_FOLDER` | Optional · Environment only | You type it (`mechframe add` lists it) | The folder a read report moves to; Newsletter bounces by default |
| `CAMPAIGNS_RESEND_WEBHOOK_SECRET` | Optional · Secret · Environment only | You type it (`mechframe add` lists it) | Only for a site that sends by Resend: the webhook's signing secret (whsec_...), for its bounces and complaints |

**From the kernel:** Every confirmation and newsletter goes by the kernel's mail (`MAIL_FROM` with `SMTP_HOST` or `RESEND_API_KEY`). Nothing sends until its postal address is set in Settings → Newsletter.

Set in the site's admin (Admin → Settings), not on the host:

| Setting | Type | Default | What it's for |
| --- | --- | --- | --- |
| `signups_open` | bool | `true` | Whether the newsletter takes sign-ups; while it's off, the forms say sign-ups are closed |
| `postal_address` | string | blank | The postal address every newsletter carries (US law; a P.O. box will do). Nothing sends until it's set |
| `footer_note` | string | `You're getting this because you asked for news from ${site_name}.` | The footer's first line; ${site_name} is the site's name |
| `send_per_hour` | int | `400` | How many newsletter copies may go out in an hour, 1 to 10,000: a sixtieth each minute. 400 by default, under a Spacemail mailbox's 500 with room for the site's own mail |

### `chargebacks` 0.1.2 (experimental)

When a buyer's bank asks for the money back: what it wants, by when, and the proof, put in Stripe as a draft.

No host variables of its own.

### `comments` 0.1.10 (experimental)

Discussions under posts and work

| Variable | Needed | On Railway | What it's for |
| --- | --- | --- | --- |
| `COMMENTS_RATE_LIMIT` | Optional · Environment only | You type it (`mechframe add` lists it) | How many comments an account, or a guest's IP address, may post, as count/period; 5/10m by default |

Set in the site's admin (Admin → Settings), not on the host:

| Setting | Type | Default | What it's for |
| --- | --- | --- | --- |
| `guests` | bool | `true` | Guests may comment; every guest comment waits for approval |
| `max_links` | int | `2` | Links one comment may hold; past it, it's held as spam |
| `badges` | json | `["artist"]` | The roles, by key, whose name shows beside a commenter's as a badge |

### `community` 0.4.12 (stable)

Live channels where members talk, reply in threads and mention each other, and direct messages between members

| Variable | Needed | On Railway | What it's for |
| --- | --- | --- | --- |
| `COMMUNITY_RATE_LIMIT` | Optional · Environment only | You type it (`mechframe add` lists it) | How many messages an account may post, as count/period; 20/1m by default |

Set in the site's admin (Admin → Settings), not on the host:

| Setting | Type | Default | What it's for |
| --- | --- | --- | --- |
| `hold_new_member_links` | bool | `true` | Hold a message with a link from an account younger than new_member_days |
| `new_member_days` | int | `7` | How many days an account counts as new, 1 to 90 |
| `hold_repeats` | bool | `true` | Hold the same words as one of the author's last 3 in that channel within 10 minutes |
| `badges` | json | `["artist"]` | The roles, by key, whose name shows beside a member's; their holders are the page's Artists |
| `member_badge` | string | `Fan` | The badge of a member who holds none of those roles |
| `direct_messages` | bool | `true` | Members can message each other; off, the inbox leaves the page and its conversations are kept |

### `contact` 0.1.8 (experimental)

The site's contact form, and an Inbox where its people read each message, reply from their own email and set spam aside.

No host variables of its own.

**From the kernel:** Its notices to the Inbox's readers go by mail too, so mail (`MAIL_FROM` with `SMTP_HOST` or `RESEND_API_KEY`).

Set in the site's admin (Admin → Settings), not on the host:

| Setting | Type | Default | What it's for |
| --- | --- | --- | --- |
| `intro` | string | `Send a message and we'll reply by email.` | The line under the Contact page's heading |
| `topics` | json | a list (see the module's MODULE.md) | What a message can be about, in the form's order; a first topic's new messages come first in the Inbox |

### `discography` 0.1.14 (experimental)

Albums, EPs and singles with tracks, credits and streaming links; tracks play from an upload, SoundCloud or Bandcamp.

No host variables of its own.

**From the kernel:** Uploads need the site's storage (`STORAGE_ENDPOINT_URL`, `STORAGE_ACCESS_KEY_ID`, `STORAGE_SECRET_ACCESS_KEY` and `STORAGE_BUCKET`, where masters go): until it's set, an upload answers 503 `discography.storage_off`, and tracks play from SoundCloud links and Bandcamp players. Stream files go in `STORAGE_PUBLIC_BUCKET` at `STORAGE_PUBLIC_URL`: without that pair, a stream file can't be made and the track fails once its tries are used. Its job runs where the jobs worker does (`JOBS_IN_WEB`).

Set in the site's admin (Admin → Settings), not on the host:

| Setting | Type | Default | What it's for |
| --- | --- | --- | --- |
| `stream_bitrate_kbps` | int | `256` | The stream file's constant bitrate, from 128 to 320 |
| `show_explicit_badge` | bool | `true` | The Parental Advisory label on explicit releases and tracks |
| `show_lyrics` | bool | `true` | Lyrics on a track's page, for tracks that have them |

### `dishes` 0.1.4 (experimental)

Dishes with their parts, versions and allergens, private until signed off; no amounts, ever.

No host variables of its own.

### `docs` 0.1.0 (experimental)

A site's guides: Markdown files kept with its code, drawn at /docs with a side menu, search and code to copy.

No host variables of its own.

### `download-codes` 0.1.1 (experimental)

A code printed on a CD, a tag or a card: whoever has it gets the files, with no account.

No host variables of its own.

### `downloads` 0.1.18 (experimental)

Private files bought through shop or granted, downloaded by short signed links, a few times each.

No host variables of its own.

Set in the site's admin (Admin → Settings), not on the host:

| Setting | Type | Default | What it's for |
| --- | --- | --- | --- |
| `per_purchase` | int | `5` | How many times each purchase may download its file |
| `link_minutes` | int | `5` | How long each download link works, in minutes (at most 360) |
| `email_guests` | bool | `true` | Guests get their download links by email |
| `in_account` | bool | `true` | Members also find their downloads in their account |

### `embeds` 0.1.4 (experimental)

YouTube, SoundCloud, Spotify and Bandcamp players from a pasted link, loaded only once a visitor plays.

No host variables of its own.

### `episodes` 0.1.4 (experimental)

A page for each video a site puts out: its YouTube player, date, summary and what it's about.

No host variables of its own.

### `error-desk` 0.1.0 (experimental)

Collects what breaks in visitors' browsers: the page, the browser and the line of code, and nothing that says who.

No host variables of its own.

### `featured` 0.2.11 (experimental)

Homepage players staff choose: ordered, schedulable lists of other modules' items or YouTube links.

No host variables of its own.

Set in the site's admin (Admin → Settings), not on the host:

| Setting | Type | Default | What it's for |
| --- | --- | --- | --- |
| `oembed_titles` | bool | `true` | Fill a pasted YouTube link's title from YouTube's oEmbed |

### `feeds` 0.1.0 (experimental)

What's new on the site as RSS, for people who follow sites in a reader: all of it, and one feed for each module.

No host variables of its own.

Set in the site's admin on Feeds, not on the host (Admin → Settings can't save them):

| Setting | Type | Default | What it's for |
| --- | --- | --- | --- |
| `left_out` | json | `["pages.page"]` | The kinds of things that are in no feed; changed on Feeds alone |
| `whole` | bool | `true` | Whether a post's whole text is in the feeds; changed on Feeds alone |
| `most` | int | `20` | How many things a feed holds, 10 to 50; changed on Feeds alone |

### `galleries` 0.1.1 (experimental)

Photo albums by event: a whole shoot uploaded at once, put in order, captioned, and looked through full screen.

No host variables of its own.

### `hours` 0.1.0 (experimental)

When a place is open, with holidays and a closed-today switch, for people and for search engines.

No host variables of its own.

Set in the site's admin on Hours, not on the host (Admin → Settings can't save them):

| Setting | Type | Default | What it's for |
| --- | --- | --- | --- |
| `zone` | string | blank | The place's time zone, such as America/New_York; changed on Hours alone |
| `week` | json | `[]` | The usual hours of each day, Monday first; changed on Hours alone |
| `place` | json | a list (see the module's MODULE.md) | What kind of place it is, its address and its phone number; changed on Hours alone |
| `holidays` | bool | `true` | Whether US holidays are asked about; changed on Hours alone |

### `licensing` 0.1.9 (experimental)

Sells beats under license tiers, each sale with its own agreement as a PDF, private files and a public check.

No host variables of its own.

Set in the site's admin (Admin → Settings), not on the host:

| Setting | Type | Default | What it's for |
| --- | --- | --- | --- |
| `credit_line` | string | blank | The credit every agreement prints; empty for "Produced by" and the beat's makers |

### `link-check` 0.1.2 (experimental)

Finds the site's dead links, missing pictures and videos or songs that stopped playing, and the pages they're on.

No host variables of its own.

### `mail-log` 0.1.3 (experimental)

Shows what became of every email the site sent, tried to send or chose not to, by address, and never what it said.

No host variables of its own.

Set in the site's admin (Admin → Settings), not on the host:

| Setting | Type | Default | What it's for |
| --- | --- | --- | --- |
| `keep_days` | int | `30` | How many days an email stays in the log; the counts by day stay 13 months, with nobody's address |

### `media` 0.2.26 (experimental)

Images and videos uploaded once, placed by any module: images cleaned of metadata, videos sent straight to the bucket.

No host variables of its own.

**From the kernel:** Uploads need storage with its public pair, `STORAGE_PUBLIC_BUCKET` and `STORAGE_PUBLIC_URL`; until they're set, uploads answer 503 `media.storage_off`.

### `nutrition-facts` 0.1.4 (experimental)

What's in one serving, in the US label's format: typed in, rounded for visitors, each source and estimate marked.

No host variables of its own.

### `pages` 0.1.8 (experimental)

The site's fixed pages, About to Privacy, written in Markdown and placed in the header's and footer's menus.

No host variables of its own.

**From the kernel:** Write with AI needs `ANTHROPIC_API_KEY` or a key saved in Settings → AI.

### `payments` 0.1.14 (stable)

Takes money for any module through Stripe's own hosted Checkout, with signed notices, whole refunds and disputes.

No host variables of its own.

Set in the site's admin on Marketplace → Payments, not on the host (Admin → Settings can't save them):

| Setting | Type | Default | What it's for |
| --- | --- | --- | --- |
| `stripe_secret_key` | string | blank | A Stripe secret or restricted key, checked with Stripe before it's sealed; saved only through Payments, after a recent sign-in |
| `stripe_webhook_secret` | string | blank | The signing secret of the Stripe webhook endpoint that sends this site its notices, sealed |
| `currency` | string | `usd` | Every price's currency, ISO 4217 in lower case; fixed once a checkout exists |
| `collect_tax` | bool | `false` | Stripe Tax adds sales tax on Stripe's page (it must be set up in Stripe first) |
| `open` | bool | `false` | Anyone can check out; until then only those who hold payments.settings.manage can, for the order that checks it (a test order; with a live key, a real one) |
| `seller_name` | string | blank | Who sells: the name on receipts and on Stripe's page |
| `seller_address` | string | blank | The seller's postal address, on receipts |
| `policies_url` | string | blank | The page of the site's shipping, returns and refund policies, on receipts and Stripe's page |

### `portfolio` 0.1.13 (experimental)

Paintings, design, animation and video by discipline, each with its picture, artist and page.

No host variables of its own.

Set in the site's admin (Admin → Settings), not on the host:

| Setting | Type | Default | What it's for |
| --- | --- | --- | --- |
| `pieces_per_page` | int | `24` | Pieces on each page of the Art page, from 6 to 60 |
| `lead` | string | blank | The line under the Art page's title |
| `commission_link` | string | blank | Where "Commission work like this" goes: a path on the site or an https address; empty hides it |

### `reactions` 0.2.4 (experimental)

Reactions on posts, comments and messages

| Variable | Needed | On Railway | What it's for |
| --- | --- | --- | --- |
| `REACTIONS_RATE_LIMIT` | Optional · Environment only | You type it (`mechframe add` lists it) | How many reactions a person may add or take back, as count/period; 60/1m by default |

Set in the site's admin (Admin → Settings), not on the host:

| Setting | Type | Default | What it's for |
| --- | --- | --- | --- |
| `palette` | json | `["fire", "love", "mind_blown"]` | The reactions offered, in the row's order: built-in keys only (fire, love, mind_blown), each once |

### `redirects` 0.1.0 (experimental)

Sends old addresses to where their pages are now, and lists the ones people ask for that lead nowhere.

No host variables of its own.

### `review-requests` 0.1.3 (experimental)

One email asking a customer for a review after the work is done. Nothing goes out until the site's owner says so.

No host variables of its own.

**From the kernel:** Every request goes by the kernel's mail (`MAIL_FROM` with `SMTP_HOST` or `RESEND_API_KEY`), from the jobs worker (`JOBS_IN_WEB`). Nothing sends until the site's owner switches it on.

Set in the site's admin (Admin → Settings), not on the host. Only Content → Review requests saves `on`:

| Setting | Type | Default | What it's for |
| --- | --- | --- | --- |
| `on` | bool | `false` | Whether review requests go out. Off until the site's owner switches it on, on the Review requests page |
| `google_link` | string | blank | The link Google gives a business to share for reviews. Nothing sends without this or the other link |
| `other_name` | string | blank | What the button for the other place says, such as Facebook |
| `other_link` | string | blank | One other place a review can be written. Not Yelp, which asks businesses not to ask |
| `subject` | string | `How did it go?` | The email's subject; ${name} is the customer's name and ${site_name} the site's |
| `message` | string | `Hi ${name},  Thank you for choosing ${site_name}. Would you leave us a review? A sentence or two about how it went is plenty, good or bad. It helps the next person decide, and it helps us do better.` | The email's words, the same for every customer; ${name} and ${site_name} are filled in |
| `postal_address` | string | blank | The postal address under every email (US law; a P.O. box will do). Nothing sends until it's set |
| `wait_days` | int | `3` | How many days after the work was done the email goes, 0 to 60 |
| `send_hour` | int | `15` | The hour each day's emails start going, 0 to 23, in UTC; they go within the next 8 hours |
| `remind` | bool | `false` | Whether a customer gets one reminder |
| `remind_days` | int | `7` | How many days after the email its reminder goes, 3 to 30 |
| `per_day` | int | `50` | The most review emails in any 24 hours, 1 to 500 |

### `roster` 0.1.11 (experimental)

A page per member of a collective, band or team: photo, what they do, bio, links and their work.

No host variables of its own.

Set in the site's admin (Admin → Settings), not on the host:

| Setting | Type | Default | What it's for |
| --- | --- | --- | --- |
| `title` | string | `Members` | The Collective page's title |
| `lead` | string | blank | The line under the Collective page's title |
| `booking_link` | string | blank | Where a member's "Book" button goes: a path on the site or an https address; empty hides it |
| `tab_names` | json | `{}` | What each kind's tab is called on a member's page, by type; kinds given one name share a tab |

### `seo` 0.1.0 (experimental)

How every public page looks on Google and when it's shared, what's missing, and a picture for the pages with none.

No host variables of its own.

**From the kernel:** Share pictures need storage with its public pair, `STORAGE_PUBLIC_BUCKET` and `STORAGE_PUBLIC_URL`; without it the rest works.

Set in the site's admin on SEO, not on the host (Admin → Settings can't save them):

| Setting | Type | Default | What it's for |
| --- | --- | --- | --- |
| `make_pictures` | bool | `false` | Make a share picture for every page that has none; changed on SEO alone |
| `colours` | json | a list (see the module's MODULE.md) | The colours those pictures are drawn in, read from the site's theme when the switch is turned on |

### `shop` 0.1.21 (experimental)

Products with variants and stock, paid on Stripe's page through payments, and orders shipped or refunded.

No host variables of its own.

### `site-watch` 0.1.1 (experimental)

Uses a site like a visitor, its forms and checkout too, and tells its owner when something breaks.

No host variables of its own.

### `snag-list` 0.1.1 (experimental)

Staff press what's wrong on the live page and say why; the spot and the screen are kept as a list to work through.

No host variables of its own.

### `social` 0.1.4 (experimental)

Shares a published post, release or product to the site's social channels through Buffer, from its own admin page.

| Variable | Needed | On Railway | What it's for |
| --- | --- | --- | --- |
| `BUFFER_ACCESS_TOKEN` | Optional · Secret · Environment only | You type it (`mechframe add` lists it) | The Buffer account's access token, from publish.buffer.com's API settings, typed into the host's variables by the owner; one saved in Settings wins over it |
| `SOCIAL_RATE_LIMIT` | Optional · Environment only | You type it (`mechframe add` lists it) | How many shares and channel checks a person may make, as count/period; 30/1h by default, under Buffer's own limit of 100 requests every 15 minutes |

Set in the site's admin (Admin → Settings), not on the host:

| Setting | Type | Default | What it's for |
| --- | --- | --- | --- |
| `buffer_token` | string | blank | A Buffer access token saved in Settings, sealed; it wins over the host's BUFFER_ACCESS_TOKEN |

### `swap-picker` 0.1.4 (experimental)

A section where a visitor picks a base or a swap; its picture, color, words and allergen line change with it.

No host variables of its own.

### `test-copy` 0.1.0 (experimental)

Makes a private copy of the live site to try an update on: its content is real, its people are made up, and its mail and payments are off.

No host variables of its own.

## Never on a live host

Read only by tests, local runs and the CLI. None of these belong in a live host's variables, `.env.example` or `railway.ts`, and `DEBUG` stays `false` there.

| Variable | What it's for |
| --- | --- |
| `MECHFRAME_ALLOW_SEED` | `1` for one run allows seeding demo rows (`mechframe seed`). Never in `.env`, `railway.ts` or a live host's variables. |
| `TEST_DATABASE_URL` | A Postgres role with CREATEDB that the test suites make throwaway databases with. |
| `HARNESS_TEST_SUPPORT` | `1` mounts the harness's test-only routes (its mail box and clock). Only the test runs set it. |
| `E2E_PORT` | The port the end-to-end tests' server uses. |
| `E2E_PYTHON` | The Python the end-to-end tests start it with. |
| `E2E_BOTH_THEMES` | 1 for the end-to-end tests' second server, a site that offers light and dark. |
| `CI` | Set by CI: Playwright refuses a `test.only` there. |

## Every secret, in one list

Typed into the host by the site's owner, and rotated by typing a new value; for `ENCRYPTION_KEYS`, the new key goes in front and the old one stays behind it.

`ANTHROPIC_API_KEY`, `BACKUPS_KEY`, `BACKUPS_SECRET_ACCESS_KEY`, `BUFFER_ACCESS_TOKEN`, `CAMPAIGNS_BOUNCE_IMAP_PASSWORD`, `CAMPAIGNS_RESEND_WEBHOOK_SECRET`, `DATABASE_URL`, `ENCRYPTION_KEYS`, `OAUTH_DISCORD_CLIENT_SECRET`, `OAUTH_GITHUB_CLIENT_SECRET`, `OAUTH_GOOGLE_CLIENT_SECRET`, `RESEND_API_KEY`, `SECRET_KEY`, `SMTP_PASSWORD`, `STORAGE_SECRET_ACCESS_KEY`.
