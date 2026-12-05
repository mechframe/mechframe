# Decisions

One short record per decision, numbered, written when the decision is made (`C:\DEV\DIRECTIVES.md`). A change to `SPEC.md` needs a record here and a line in its change log, in the same PR.

| # | Decision | Status |
| --- | --- | --- |
| [0001](0001-backend-python-fastapi.md) | Backend in Python with FastAPI | Locked |
| [0002](0002-copy-in-modules.md) | Modules are copied into each site | Locked |
| [0003](0003-homemade-auth.md) | Homemade auth, owned by the kernel | Locked |
| [0004](0004-typescript-port-path.md) | Study a TypeScript port after v1.0 | Noted |
| [0005](0005-spec-first-validation.md) | Spec first, validated by three real modules | Locked |
| [0006](0006-vibrant-mindz-first-site.md) | The new Vibrant Mindz site is the first site | Locked |
| [0007](0007-kernel-notifications-moderation.md) | Kernel gains notifications and moderation | Applied |
| [0008](0008-repo-license-jobs-admin.md) | Repo, license, job queue and admin shell | Locked; the repo's visibility superseded by 0011, the admin shell's looks by 0040 |
| [0009](0009-k1-kernel-conventions.md) | Conventions settled while building the kernel's core (K1) | Applied; the module-switch read changed after the audit |
| [0010](0010-auth-http-contract.md) | The auth HTTP contract, and test support in the harness | Applied; its clock rule narrowed by 0013 |
| [0011](0011-public-repo.md) | The GitHub repo is public, for now | Applied; its CI claim corrected by 0015 |
| [0012](0012-keyed-one-time-secrets.md) | One-time secrets are kept as keyed hashes | Applied; amended 2026-11-14 |
| [0013](0013-auth-rules-from-the-audit.md) | Auth rules the audit found missing | Applied |
| [0014](0014-bounded-password-hashing.md) | Password hashing is bounded | Applied |
| [0015](0015-ci-gate-wiring.md) | How CI wires the quality gate | Applied |
| [0016](0016-spec-catches-up-with-the-code.md) | The spec catches up with the code | Applied |
| [0017](0017-retire-the-spec-doc.md) | Retire the claude.ai Spec doc | Applied |
| [0018](0018-module-roadmap-and-contract-hooks.md) | The module roadmap after v1.0, and the contract hooks it needs | Accepted; hooks 1 to 9 applied (11 and 12 under 0072 and 0082), 10 waits (0052) |
| [0019](0019-sign-in-limits-as-tiers.md) | Sign-in waits are rate-limit tiers, and second factors are limited per account | Applied |
| [0020](0020-sign-up-defaults.md) | Sign-up is closed until a site opens it, and its mail and links have limits | Applied |
| [0021](0021-codes-and-links.md) | An email code or link is one first factor, live once per account | Applied |
| [0022](0022-password-resets.md) | A reset ends every way in and marks the address verified | Applied |
| [0023](0023-verification-resend.md) | A signed-in account can ask for a new verification link | Applied |
| [0024](0024-email-change.md) | Email change is confirmed by the new address and undone by the old | Applied |
| [0025](0025-password-change.md) | A password change keeps its own session and gives way to a reset | Applied |
| [0026](0026-totp-setup-and-confirm.md) | A TOTP is set up, then confirmed by a code that can't be used again | Applied |
| [0027](0027-totp-removal-and-recovery-codes.md) | Removing a TOTP is a second-factor reset; new recovery codes need one | Applied |
| [0028](0028-passkeys.md) | Passkeys sign in alone or as a second factor; removing one is a second-factor reset | Applied |
| [0029](0029-vibrant-mindz-order.md) | The kernel's remaining work, in the order the Vibrant Mindz site needs it | Accepted |
| [0030](0030-second-factor-undo.md) | A passkey or TOTP someone else added is undone from its mail | Applied |
| [0031](0031-moderation-permission.md) | The kernel declares `kernel.moderation.act`, and a custom role is staff | Applied |
| [0032](0032-kernel-storage.md) | Kernel storage: two buckets, short signed links, downloads by default, and moto for the tests | Applied |
| [0033](0033-kernel-email.md) | Kernel email: templates a site can reword, and SMTP first, Resend only where SMTP is blocked | Applied |
| [0034](0034-rename-to-mechframe.md) | The project becomes MechFrame, after K3 | Accepted |
| [0035](0035-kernel-jobs.md) | Kernel jobs: a Postgres queue enqueued in the caller's transaction, at least once, with the worker in the web process by default | Applied |
| [0036](0036-kernel-events.md) | Kernel events: deliveries are jobs written at emit, so the jobs table is the outbox | Applied |
| [0037](0037-kernel-audit.md) | Kernel audit: one append-only log for every module, auth's widened | Applied |
| [0038](0038-kernel-notifications.md) | Kernel notifications: one template per key, each person's choice per key, and one-click unsubscribe | Applied |
| [0039](0039-kernel-moderation.md) | Kernel moderation: reports on declared kinds, one case per thing, filters that hold, bans as suspensions | Applied |
| [0040](0040-admin-shell-design.md) | The admin shell is built to the Vibrant Mindz canvas design, styled by tokens (amends 0008) | Decided; applied in K4 |
| [0041](0041-public-rendering.md) | Public rendering: one `page()` per address, matched by `routes.public`; the shell, `WEB_DIST` and the kernel's files | Applied |
| [0042](0042-web-kernel.md) | The web kernel: typed answers and a client from committed specs, kernel pages in one list, `--mf-*` tokens, the admin to the boards | Decided; applied in K4 |
| [0043](0043-sign-in-and-account-screens.md) | The sign-in and account screens: a frame of their own, the site's look in the kit, `GET /api/auth/security`, the device routes written down | Decided; applied in K4.5 |

| [0044](0044-admin-shell.md) | The admin shell: sections in the sidebar, "Needs you" for those who can act, the log naming its people, an info tone | Decided; applied in K4.6 |

| [0045](0045-people-and-roles.md) | People and roles in the admin: who may grant and edit what, the locks that keep the last owner, `auth.role.manage` | Decided; applied in K4.7 |

| [0046](0046-settings-features-system.md) | Settings, Features and System: the sign-up mode as a setting, switches that announce themselves, failed jobs that can only be discarded | Decided; applied in K4.8 |
| [0047](0047-cli-and-site-template.md) | The CLI and the site template: copied from the checkout, a site's exact layout, hashes that ignore line endings, what waits | Decided; applied in K5 from #91 |
| [0048](0048-site-pages-and-template.md) | The site's own pages, `kernel.load_module`, and how a site runs: always on, `backend` on the path, Railway as code | Decided; applied in K5.2 (#92) |
| [0049](0049-destructive-migrations-wait.md) | A destructive migration waits for the owner: named back with `--confirm-destructive`, once its branch holds data | Decided; applied in K5.3 (#93) |
| [0050](0050-add-and-remove.md) | `mechframe add` and `remove`: what each writes, what `remove` keeps, and how `requires` reads a range | Decided; applied in K5.4 (#94) |
| [0051](0051-create-owner.md) | The site's owner, made from the server: the reset's own link, and only an owner's address once there is one | Decided; applied in K5.5 (#95) |
| [0052](0052-the-contract-hooks.md) | The ten contract hooks: their shapes and their order | Accepted; hooks 1 to 9 applied (#97 to #99, #102, #103, #107, #109, #110, #200); 10 waits (2026-12-02) |
| [0053](0053-upgrade-kernel.md) | `mechframe upgrade kernel`: the new copy from a Git ref, the base from the lock's commit, each file three ways, whole or not at all | Decided; applied in #111 |
| [0054](0054-route-body-limits.md) | A module's routes may take a larger body than MAX_BODY_BYTES (`BODY_LIMITS`), at most 64 MB, while it's on | Decided; applied with the media module |
| [0055](0055-markdown-editor.md) | The kernel makes Markdown into HTML, and the kit has its editor (`MarkdownEditor`, `Prose`, `SearchFields`) | Decided; applied in #118 |
| [0056](0056-loaded-links-and-the-footer-menu.md) | A link slot's entries may be loaded from a module's API (`defineModule`'s `links`), and the footer has a menu, `nav.footer` | Decided; applied with the pages module (#121) |
| [0058](0058-ai-writing-help.md) | The kernel's AI writing help: a key saved in Settings → AI wins over `ANTHROPIC_API_KEY`, `ai.client(db)`, Settings → Writing's rules and styles, and Write with AI in every editor | Decided; applied in the AI PR (blog 0.1.2) |
| [0059](0059-notify-holders.md) | A notice to everyone who holds a permission, `notifications.notify_holders` (0057 and 0058 are blog's) | Decided; applied with the contact module |
| [0060](0060-text-slots.md) | Two text slots the kit draws, `editor.tools` (the kernel's buttons first) and `prose.embed` (a player for a lone link) | Decided; applied with the embeds module |
| [0061](0061-the-accounts-name.md) | The account's name: set on Profile by the person, or in People by staff who outrank them; cleaned, audited without the name, no migration | Decided; applied with its PR |
| [0062](0062-queue-message-public.md) | A module may queue a message it rendered itself: `email.queue_message` on the public surface, with only RFC 8058's two headers (0061 is the account's name field) | Decided; applied with the campaigns module |
| [0063](0063-the-signed-out-session-read.md) | The session read answers a signed-out visitor 200 `{"user": null}`, public and never cached, so a public page logs no 401; a dead cookie is left alone | Decided; applied with its PR |
| [0064](0064-the-ais-model-from-anthropics-list.md) | The AI's model is picked in Settings → AI from Anthropic's newest Opus, Sonnet and Haiku, read every time; saved only through its own route (`own_route`), which checks the list | Decided; applied with its PR |
| [0065](0065-generated-covers.md) | Generated covers: Claude draws an SVG, the kernel's new `kernel.svg` cleans it to an allowlist and renders it with Inter, and media keeps only a PNG; the site's colours come from the editor, its name is set by code | Decided; applied with blog 0.1.4 |
| [0066](0066-the-footer-waits-for-the-page.md) | The site frame draws nothing after an empty `<main>`, so the page and the footer arrive together and a first load never moves the footer; `!important`, to win over a site's own unlayered footer styles | Decided; applied with its PR |
| [0067](0067-social-posting.md) | Social posting, the module `social`: any module's public thing shared to the site's channels through Buffer by its content type and id, its link from the kernel's `server_copy.preview`, its card in the props slot `content.share` that a module's admin page draws with `ShareParts`; by hand, each share stored before it's sent; the token on the host or saved in Settings, the saved one winning | Decided; applied with its PR |
| [0068](0068-reactions.md) | Reactions, the module `reactions`: Fire, Love and Mind blown under any module's live thing, named by its content type and id and checked through item references (`kernel.refs`), its row in the props slot `content.reactions` that a module's public page draws with `ReactionParts`; a palette of built-in reactions; a verified member adds, a member takes back their own, one row each; the kernel's `signInFor` on its web surface | Decided; applied with reactions 0.1.0 |
| [0069](0069-comments.md) | Comments, the module `comments`: discussions under any module's live thing, named through item references and drawn by the props slot `content.comments` (`CommentParts`); `refs.Ref.open` for a thing's own switch; page parts (`server_copy.Part`, `Page.thing`) so a post's approved comments join its server copy; each comment's heart reactions' `love`, so comments requires reactions; a guest's comment and anyone's first wait for staff, held text kept in Spam; one level of replies; replies by mail, a guest's once confirmed; the kit's `TimeAgo` | Decided; applied with comments 0.1.0 |
| [0070](0070-audio-through-soundfile.md) | Uploaded audio goes through soundfile (libsndfile, LGPL) into an MP3 stream at a constant bitrate, PyAV having lost the licence check; the public bucket's origin joins `media-src` | Decided; applied with the discography module |
| [0071](0071-a-player-modules-hand-items-to.md) | audio-player is a player modules hand items to, requiring only the kernel; plays counted once per listener a day under a daily salt, with nothing kept that identifies anyone; the kernel's `client_address` made public | Decided; applied with the audio-player module |
| [0072](0072-item-references.md) | Item references, hook 11: a module's `refs.py` gives what another may point at, and `kernel.refs` asks the modules on, so featured and discography never require each other | Decided; applied with its PR, before featured 0.1.0 |
| [0073](0073-featured.md) | featured: the homepage's players as slots an admin makes and staff fill with other modules' items or YouTube links, live worked out at each read with no job, a save the whole list under the slot's lock, titles from YouTube's oEmbed | Decided; applied with featured 0.1.0 |
| [0074](0074-portfolio.md) | portfolio: pieces by discipline, each with one picture, an account it's credited to and an address of its own; `portfolio.piece.add` for an artist's own pieces and `portfolio.piece.manage` for every piece, since `require_owner_or` passes anyone holding the permission it names; video a YouTube link for now | Decided; applied with portfolio 0.1.0 |
| [0075](0075-bandcamp-player.md) | Bandcamp's own player: a track's, else its album's, kept from the pasted embed code; audio-player's queue goes on without it, and a page's Listen takes turns through `useExclusive`; embeds gives the frame alone | Decided; applied with discography 0.1.5 and embeds 0.1.2 |
| [0076](0076-roster.md) | roster: a page per member, hidden until shown, in staff's order; their work picked through item references and shown in tabs the settings name; `roster.profile.edit` for a member's own page and `roster.profile.manage` for every profile; disciplines a filter, kept by the owner | Decided; applied with roster 0.1.0 |
| [0077](0077-reads-make-what-the-site-names.md) | A read may make the rows the site's code names: SPEC 7's "Nothing changes state on GET" gains one exception, an admin read making or bringing up to date the rows named through the site's options, idempotent, audited and decided by nothing in the request | Decided; applied with #186 |
| [0078](0078-the-moderation-queue.md) | The kernel's Moderation queue: a case keeps the thing in words and a guest's name from its opening (`kernel_0019`); its view names the author with their earlier cases, leads with the reason most reported and lists the actions the person asking may take; Handled, oldest first, counts; one click, a reason defaulting to the leading one; the moderators' log with names; the Dashboard's card and "Needs you" item | Decided; applied with its PR |
| [0080](0080-uploads-straight-to-the-bucket.md) | Uploads straight to the bucket, amending 0054: `kernel.uploads` signs one browser PUT per ticket, its type, length and download header fixed; `finish` checks what landed and deletes what doesn't match; tickets pruned after a day; `connect-src` gains the store's address; the bucket's CORS is the owner's step | Decided; applied with its PR, before media 0.2.0 |
| [0081](0081-hook-11-uses-and-uploads.md) | Hook 11 gains uses and uploads: a module that points says where it places things (`refs.py`'s `USES`, read through `refs.uses`), so the owner shows "Used in" and holds a delete; the web slot `refs.upload` offers to make a module's own type from a file, drawn by the module that points, each file sent to its own module's routes | Decided; applied with its PR, before media 0.2.0 and featured 0.2.0 |
| [0082](0082-hook-12-site-options.md) | Hook 12, the site's options: a module that takes them gives the type as `__init__.py`'s `SITE_OPTIONS`; the site gives a value in `app/site/options.py`'s `OPTIONS`, handed to `create_app(options=)` and every process it starts; `kernel.site_options(id)` reads it; the start refuses what it can't take; never a setting | Decided; applied with #183, filled first by featured 0.2.0 (#186) |
| [0083](0083-media-videos.md) | media 0.2.0's videos: `media_video`, uploaded straight to the bucket through `kernel.uploads`, the first frame kept as the video's own WebP poster, a poster from Images a use of that image, WebVTT captions, a YouTube link through embeds, a delete held while hook 11's `USES` place it; the browser checks an MP4's codecs (H.264 and AAC) before a byte is sent; `Landed` gains the file's name | Decided; applied with media 0.2.0 |
| [0084](0084-featured-uploads-kinds-uses.md) | featured 0.2.1: the picker draws `refs.upload` entries, Players holding each file until the thing it makes is in the list and ready; kinds on items (`featured_0003`), a kept one kept when a save leaves `kind` out; hook 11's `USES`, one use for each player holding an item whatever its dates | Decided; applied with featured 0.2.1 |
| [0085](0085-community.md) | community 0.1.0, the channels: writes over HTTP, a socket that only tells, fanned out between processes by Postgres `LISTEN`/`NOTIFY` (amending SPEC 2's Redis), a 60-second ticket sealed with the kernel's crypto and checked against the session cookie, presence by row, holds for a new member's link and repeats (`FILTER_REASONS` gains `new_member` and `repeat`), slow mode under an advisory lock, announcements on `kernel.content.published` | Decided; applied with community 0.1.0 |
| [0086](0086-payments.md) | payments 0.1.0: Stripe's hosted Checkout for any module, priced from the seller's rows; signed notices in Stripe's 300 s window of the kernel's clock, each kept once; whole refunds emitted once, from the site or Stripe's dashboard; the key sealed, checked with Stripe and saved after a recent sign-in, the owner's alone; a module's `schemas.py` may give `OWN_ROUTE`, fields the Settings form refuses; opening after steps 1 to 4, a test order before | Decided; applied with payments 0.1.0 |
| [0087](0087-shop.md) | shop 0.1.0: products with variants, held through checkout by a guarded update under a lock wait (not `NOWAIT`), the order, its hold and payments' start in one transaction; payments' events acted on once each in any order; shipping rates by region; the kernel's `events.listeners`, so Delivers offers only types whose module hears `shop.order.paid` | Decided; applied with shop 0.1.0 |
| [0089](0089-shop-admin-order-actions.md) | shop 0.1.1's admin pages: Marketplace › Products, its editor and Orders to VM Website's boards; the answers gain what the boards draw (who handles a product, an order's items in words, whether it ships, member or guest, the oldest to ship, its picture) and `POST /admin/preview`; the shipping rates folded under Orders; the web slot `shop.order.actions`, its part given `{orderId, number, status, delivers}` and drawn by the kernel's `OrderActionParts` | Decided; applied with shop 0.1.1 |
