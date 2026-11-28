---
feature: Comments, the `comments` module (decision 0069; module plan §9; step 3's third)
status: approved
approved: 2026-11-28, as recommended ("Approve as recommended"): §8's seven answers
plan: `dev plans/done/2026-11-28-next-session-m4o-comments.md` §4, 2 and 3
pr: — (read from GitHub just before the push)
---

# Contract: comments

## 1. Goal

Under a blog post, anyone reads the approved comments, Top or Newest, and a member or a guest writes one or replies. A guest's comment, and anyone's first, waits until staff approve it on Admin › Community › Comments to approve; after that a member's comments show at once. Each comment takes reactions' heart, can be reported to the kernel's moderation queue, and its author can ask to be emailed replies. That's what VM Website's Post, AdminComments, AdminDashboard and AdminSettings boards draw.

Any module can put the same comments under its own things, as with reactions: one line on its page and an item-references source (hook 11).

## 2. Interfaces

**How a module takes comments, with no import either way** (decision 0068's way). Blog stays usable without comments:
- **The back end:** a comment names its thing by type and id, `{type: "blog.post", id}`, and comments asks `kernel.refs.find` whether it's there, live and open (below). It never reads blog's rows.
- **The web:** a new props slot, `content.comments: {id, lazy: LazyOf<CommentPartProps>}[]`, `CommentPartProps = {type: string; id: string}`, drawn by the kit's new `<CommentParts type id />` beside `ReactionParts`, which draws nothing while no part is there. It joins `GIVEN_SLOTS` (SPEC 8).

**The kernel's other additions** (decision 0069; SPEC 6, 8 and 9):
- **`refs.Ref.open: bool = True`:** people may respond to the thing now. Blog sets it from the post's existing `allow_comments` (§8, 6).
- **Parts of a page's server copy** (§8, 5): `server_copy.Page` gains `thing: tuple[str, uuid.UUID] | None = None`, and a module gives `InstalledModule(page_parts=...)` a `server_copy.Part` with `async def words(self, db, type, id) -> Html | None`, appended to that page's words, each in its own `try`.
- **`ReactionPartProps`** gains `keys?: string[]` (a subset of the palette, in its order) and `small?: boolean` (the 40px pill, 14px text, the board's comment row).

**Comments' routes**, under `/api/comments`; every answer an `Answer`, every error a problem with a `comments.*` code:

| Route | Access | What |
|---|---|---|
| `GET /?type=&id=&sort=top\|newest&cursor=` | `public`, `optional_user` | `Thread {items: [ThreadComment], next_cursor}`: 20 top-level comments a page, each with all its approved replies |
| `POST /` | `optional_user`; a member through `moderation.can_post` and a verified address; a guest while `guests` is on; `COMMENTS_RATE_LIMIT` | `NewComment {type, id, parent_id?, body, name?, email?, email_replies, bot}` → 201 `Posted {id, shown: bool}` |
| `POST /guests/confirm`, `POST /unsubscribe` | `public` | `{token}` → 204; the pages `/comments/confirm` and `/comments/unsubscribe`, drawn as the Confirm and Unsubscribe boards |
| `GET /admin?status=waiting\|approved\|spam&cursor=` | `comments.comment.approve` | `Queue {items: [QueuedComment], counts: {waiting, approved, spam}, oldest_waiting_at, next_cursor}`: Waiting oldest first, Approved and Spam newest decided first |
| `POST /admin/{id}/approve`, `/reject`, `/spam` | `comments.comment.approve` | From `waiting`, and approve from `spam` too → `QueuedComment` |
| `POST /webhooks/unsubscribe?token=` | `public` | A mail client's one click (RFC 8058) → 204 |

- `ThreadComment {id, name, badge: str | null, at, html, removed: bool, hearts: int, replies: [ThreadComment]}`: a removed one has `name`, `html` and `badge` null. `QueuedComment {id, name, kind: "guest" | "member", on: {title, path}, at, body, reason}`.
- **Who waits** (`reason`): `guest` ("Guests always wait for approval"), `first` ("Their first comment"); anyone's first waits, staff's too, and a member with a shown comment is shown at once. Held text goes to Spam with its reason: the bot check (hook 5's `bot.verify`, form `comments.comment`), the kernel's filters (`moderation.screen`), more than `max_links` links, or the spam memory (§8, 3). A guest is answered `shown: false` either way.
- **The refusals:** `comments.unknown_type` 404, `comments.not_found` 404 (gone or not live), `comments.closed` 409 (`open` false), `comments.guests_off` 403, `comments.bad_parent` 422 (another thing's, or not approved), `comments.decided` 409 (acting on one not waiting), `comments.email_unverified` 403; the kernel's 401, 403 `kernel.timed_out` and 429.
- **The words:** 1 to 2,000 characters of plain text. The server makes `html`: escaped, paragraphs and line breaks, and `http(s)` links with `rel="ugc nofollow noopener"`, cleaned by nh3.
- **Replies** go one level (§8, 2): Reply on a reply answers its top-level comment.
- **Top** is most hearts, then newest, from reactions' new `public.py` `async def counts(db, type: str, ids: Sequence[uuid.UUID], key: str) -> dict[uuid.UUID, int]`; so comments `requires` reactions `^0.2` (§8, 1).
- **Reports** use the kernel's `POST /api/kernel/moderation/reports` with `{type: "comments.comment", id}`. Comments declares that kind, actions `hide` and `delete`; either turns an approved comment into "This comment was removed." while it has replies, and takes it away otherwise.
- **Replies mailed** when a reply is shown and its parent's author ticked "Email me replies": a member through `notifications.notify(..., "comments.reply", ...)`; a guest by `comments.guest_reply` mail with a one-click unsubscribe, only once their address is confirmed (§8, 4).

**The service,** `backend/comments/service.py`, the routes thin over it: `thread`, `post`, `queue`, `decide`, `confirm_guest`, `unsubscribe`, and the moderation kind's `describe` and `apply`.

**The web:** `module.web.ts` fills `content.comments` with `Comments`, `nav.admin` with "Comments to approve" (section Community, permission `comments.comment.approve`) and the page `/admin/comments`, drawn to the boards' words (§1); and the kernel's dashboard gets the attention item "[n] comments are waiting for approval" / "Guest comments stay hidden until someone approves them. The oldest has waited [n] days." / "Review comments". Each comment's heart is `<ReactionParts type="comments.comment" id keys={["love"]} small />`.

**Blog 0.1.9:** `refs.py` sets `open`; its post page sets `thing` and draws `<CommentParts type="blog.post" id={post.id} />` after the article, where the board draws the section.

**Settings** (section `comments`, through the kernel's settings route, no screen, as reactions'): `guests: bool = true` (the owner's Q4), `max_links: int = 2`, `badges: list[str] = ["artist"]` (the roles whose name shows as a badge). **Env:** `COMMENTS_RATE_LIMIT`, by default `5/10m`, per account or, for a guest, per IP address. **Job:** `comments.prune`, daily: rejected and spam after 30 days, and a guest row left with no comment. **Export and erase:** a person's comments, and a guest's under their verified address (contact's way); erase removes the words, leaving the placeholder where replies hang on it.

## 3. Data

Branch `comments`, migration `comments_0001_comments.py` (`comments_0001`), `depends_on` `kernel_0002`. No row-level security: each route checks the person and the thing.

| Table | Column | Type | Null | Default / FK / index |
|---|---|---|---|---|
| `comments_comment` | `id` | `UUID` | no | PK |
| | `target_type`, `target_id` | `String(80)`, `UUID` | no | as reactions'; no FK (SPEC 10) |
| | `parent_id` | `UUID` | yes | → `comments_comment` `ON DELETE CASCADE`; index |
| | `author_id` | `UUID` | yes | → `auth_user` `ON DELETE SET NULL`; index |
| | `guest_id`, `guest_name` | `UUID`, `String(80)` | yes | → `comments_guest` `ON DELETE SET NULL`; CHECK not both `author_id` and `guest_id` |
| | `body`, `html` | `Text` | no | CHECK `length(body) <= 2000` |
| | `status` | `String(12)` | no | CHECK in `waiting`, `approved`, `rejected`, `spam`, `hidden`, `removed` |
| | `reason` | `String(40)` | yes | why it waits or was held |
| | `email_replies` | `Boolean` | no | `false` |
| | `created_at`, `decided_at` | `timestamptz` | no, yes | `now()`; index `(target_type, target_id, status, created_at)` and `(status, created_at)` |
| `comments_guest` | `id` | `UUID` | no | PK |
| | `email`, `email_normal` | `String(254)` | no | UNIQUE `email_normal` |
| | `confirmed_at`, `created_at` | `timestamptz` | yes, no | `now()` |
| | `token_hash` | `String(64)` | yes | the live confirmation link, SHA-256, as campaigns' |

## 4. Files

- **New:** `modules/comments/` from `modules/_comments/` (removed), laid out as reactions: `module.json` 0.1.0 `experimental`, `requires.modules` `reactions ^0.2`; `backend/comments/` (`__init__.py`, `models.py`, `schemas.py`, `service.py`, `router.py`, `moderation.py`, `refs.py` for `comments.comment`, `server_copy.py`, `jobs.py`, `privacy.py`, `emails/`, `public.py` empty); `migrations/`; `tests/`; `web/` (`module.web.ts`, `Comments.tsx`, `AdminComments.tsx`, the two landings, `comments.css`, `schema.ts`); `docs/decisions/0069-comments.md`.
- **Changed:** the kernel (`refs.py`, `server_copy.py`, `modules.py`, `web/src/slots/` with `CommentParts.tsx`, `ReactionPartProps`); reactions 0.2.0 (`public.py`, `ReactionRow`'s `keys` and `small`); blog 0.1.9; `SPEC.md` (6, 8, 9 and the change log); the generated files.

## 5. Conventions this follows

`CLAUDE.md` (Rules; Two lanes); SPEC 7, 8, 9, 10 and 14.7; `dev plans/contracts/reactions.md` and decision 0068; decision 0072; hook 5 (decision 0052) and contact for a guest's form; campaigns for a confirmed address; `k3-moderation.md` and `k3-notifications.md`; skills `mechframe-module-extractor`, `module-contract-lint`, `alembic-multi-module-migrations`; the memory note "New module: hidden tests".

## 6. Non-goals

- @mentions and `comments.mention` (no board draws them).
- Editing or deleting one's own comment (no board draws it); erase and moderation cover removal.
- Undo on the queue, a Rejected tab, bulk actions, search, or the queue's paging beyond a cursor.
- Pictures beside names: the board's placeholder circle until profiles.
- A count in the heading, live updates, structured data for comments.
- Comments on discography's, portfolio's or other things: each its own PR.
- A learning spam filter (§8, 3), and the community bridge (plan §9).

## 7. Acceptance

- `tests/backend/`: each route's access; each refusal; who waits and why; a guest's answer the same when held; the spam memory; one level of replies; Top's order from hearts; a removed comment keeps its replies; the mail to a member and to a confirmed guest only, unsubscribe; the moderation kind; `refs` and the server copy's part; prune; migration round trip; export and erase.
- `tests/contract/`: the routes over HTTP alone. Kernel: `Ref.open`, `Part` and `CommentParts` drawing nothing while off. Blog: `open` and the page's part.
- Web: `Comments` (guest, member, signed out, closed, sorted, More comments, the heart, Report, removed), `AdminComments` (tabs, banner, each action's line, empty states), both themes, axe clean.
- E2e `comments.spec.ts`: a guest's comment waits, staff approve it, it shows with its heart; a member's first waits and second shows.
- `module-contract-lint`, `tests/` and `kernel/tests/contract/`, the brand check, `mechframe add reactions`, `mechframe add comments`, then `mechframe check`. **Live:** VM Website's board check of the Post and AdminComments pages.

## 8. The owner's answers (2026-11-28, each as recommended)

1. **The heart:** each comment takes reactions' Love alone, drawn small as the board's heart pill, and Top sorts by it, so comments requires reactions (0.2.0 adds `counts` and the row's `keys` and `small`)? The alternative, comments' own likes, would be a second reactions. *Recommended:* yes.
2. **Replies:** one level, as the board draws, a reply to a reply joining its top-level comment, rather than the plan's two? *Recommended:* the board's one.
3. **"Spam teaches the filter":** nothing learns today. Make it true in a small way: once staff mark someone's comment as spam (a guest by address, a member by account), their later comments go straight to Spam until staff approve one? Or change the words. *Recommended:* the small way.
4. **A guest's "Email me replies":** a guest confirms their address once, by a link mailed when they first tick it, before any reply is mailed, each with a one-click unsubscribe? *Recommended:* yes; otherwise anyone could have replies mailed to someone else's address.
5. **Approved comments in what search engines read** (the AdminComments note): the kernel's new page parts, so comments adds the newest 50 approved top-level comments and their replies to the post's server copy without blog knowing comments? *Recommended:* yes.
6. **Closing a post's comments:** blog's existing per-post "Allow comments" closes them, through `Ref.open`: the comments stay and the form gives way to "Comments are closed."? *Recommended:* yes.
7. **What the boards leave out**, for VM Website's session to draw or confirm (proposed words):
   - signed in, the form drops Name and Email and the note reads "Your first comment shows once a moderator approves it." (only before a first is approved);
   - after posting a comment that waits: "Thanks. Your comment shows once a moderator approves it.";
   - Report opens a dialog with the kernel's reasons; signed out goes to sign-in, as reactions does;
   - the badge names the commenter's role from `badges`, only "Artist" by default, on replies too;
   - the time as relative words ("2 days ago", the full date in its `title`), by a small helper the kit gains, since it has none;
   - the Settings button on Comments to approve goes to Settings › Features.

## Changes after approval

- **2026-11-28, as built:**
  - **Staff's first comment waits too,** as anyone's does: the board says "anyone's first comment", and checking a permission in a module would need the kernel's internals (§2's "Who waits" said staff showed at once).
  - **A guest's confirmation is mailed when their comment is approved,** not when they tick the box, at most once a day: a held comment never mails anyone's address. `comments_guest` gains `token_sealed` (so a reply's mail can carry the unsubscribe link, as campaigns keeps its token) and `asked_at`.
  - **Unsubscribe** turns off replies by mail on all of the guest's comments.
  - **`Thread` gains `waits`:** whether the reader's comment would wait, so a member's note shows only until one of theirs has shown (§8, 7).
  - **The answer model `CommentOn`,** not `Thing`: social has a `Thing`, and the two would share one name in the site's OpenAPI.
  - **The decisions route** is `POST /admin/{id}/{verdict}`, `verdict` one of `approve`, `reject` and `spam`: the same three paths.
  - **Reactions' `web/public.ts`** gains `primeReactions`, so a page's hearts are one read rather than one a comment, and a row's read is kept 30 seconds.
  - **The migration grants** `comments.comment.approve` to admins and editors, as portfolio's grants its permissions; the downgrade takes every grant of it.
  - **The cursor** of a thread and of the queue is an offset: a thread reads at most 1,000 top-level comments.
  - **A member with no display name** shows as "A member", never their address.
- **2026-11-28, the review round on #175 (Codex and cubic):**
  - **Staff may approve a comment held as spam** (`POST /admin/{id}/approve` from `spam`), and Spam's rows draw Approve: otherwise the spam memory (§8, 3) had no way out. The AdminComments board draws no action on Spam; VM Website is told.
  - **A mail client's one click** posts to `POST /api/comments/webhooks/unsubscribe?token=`, under `webhooks/` as the kernel lets another site's writes through only there; the mail's own link still opens the page.
  - **`comments.comment` can't be commented on** (`comments.unknown_type`): a comment takes replies only.
  - **The thread** reads only its page's replies, and Top's hearts for the top-level comments alone.
  - **A timed-out member's refusal** comes before the rate budget is spent.
  - **A badge's role key** takes the kernel's role grammar.
  - **A reply under a removed comment** sends the reply's own id, which the server takes to its top-level comment.
  - **The guest's limit** is per IP address, as `account_or_address` keys it; the words said "address".

