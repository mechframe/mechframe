# comments

Discussions under any module's live things: approved comments, Top or Newest, replies one level in, a guest's comment and anyone's first waiting for staff on Comments to approve, reactions' heart on each, reports to the kernel's queue, and replies by mail. The contract is `dev plans/contracts/comments.md`; the decision is 0069.

## What it does

- **The thread** under a thing, as VM Website's Post board draws it: "Comments", Top (most hearts, then newest) or Newest, 20 top-level comments a page with all their approved replies, then More comments. Each comment shows its author's name, a badge for the roles the settings list ("Artist"), its time in words, its words, its heart (reactions' `love`), Reply and Report. A comment staff took away reads "This comment was removed." while replies hang on it.
- **The form:** Your comment, and a guest's Name and Email "(never shown)", Email me replies, Post comment. A guest's comment waits for staff, and so does anyone's first; after a member's first has shown, theirs show at once. The bot check (hook 5), the kernel's word and link filters, more links than `max_links`, or someone staff last marked as spam hold a comment in Spam, never dropped; a guest is answered the same either way.
- **Comments to approve** (`/admin/comments`, under Community): the banner while comments wait, Waiting, Approved and Spam with their counts, and Approve, Don't publish and Spam on each waiting comment. The Dashboard says how many wait.
- **Replies by mail:** a member through the kernel's notification `comments.reply`; a guest once they've confirmed their address by the link mailed when their first such comment is approved, each mail with a one-click unsubscribe.
- **Closed:** a thing its module gives as not `open` (blog's "Allow comments" off) keeps its comments and takes no more.
- **Search engines** read the newest 50 approved comments with the post (the kernel's page parts, decision 0069).

## Use when / avoid when

- Use when visitors should discuss posts, tracks, beats, artwork or videos, and several kinds of content need the same comments, moderated in one place.
- Avoid when the site wants live chat rooms (use community), or nobody can approve comments.

## What it adds

- **Routes**, under `/api/comments`:
  - `GET ?type=&id=&sort=&cursor=` (public): a page of the thread.
  - `POST` (a member who may post, or a guest while `guests` is on; `COMMENTS_RATE_LIMIT`): a comment or a reply.
  - `POST /guests/confirm` and `POST /unsubscribe` (public): a guest's links.
  - `GET /admin?status=` and `POST /admin/{id}/approve|reject|spam` (`comments.comment.approve`): Comments to approve; a comment held as spam may still be approved.
  - `POST /webhooks/unsubscribe?token=` (public): a mail client's one click.
  - The two that stop replies, and their page, answer while comments are switched off (0.1.9, decision 0159); a reply still in the mail queue then isn't sent.
- **Pages:** `/comments/confirm` and `/comments/unsubscribe` (noindex), and `/admin/comments`.
- **Slots:** `content.comments` (`Comments`) and `nav.admin` ("Comments to approve").
- **Permission:** `comments.comment.approve` (admins and editors).
- **Tables:** `comments_comment` and `comments_guest`, migration `comments_0001` on the branch `comments`.
- **Job:** `comments.prune`, daily at 04:20 UTC: rejected and spam comments 30 days after they were decided or held, and guests left with no comment.
- **Hooks:** `comments.comment` through item references (so reactions can count its hearts) and moderation (hide and delete); the page part (`PARTS`); the Dashboard's `comments.waiting`; the notification `comments.reply` and the mails `comments.guest_confirm` and `comments.guest_reply`; export and erase.

## Settings and env vars

- **The settings section `comments`:** `guests` (true: guests may comment), `max_links` (2) and `badges` (`["artist"]`, the roles whose name shows as a badge). Saved through the kernel's `PUT /api/kernel/admin/settings/comments` under `kernel.settings.manage`, with no screen of its own in 0.1.0.
- **`COMMENTS_RATE_LIMIT`** (optional): how many comments an account, or a guest's IP address, may post, as count/period; `5/10m` by default (`docs/HOST-VARIABLES.md`).

## Install notes

`mechframe add reactions`, then `mechframe add comments` (it requires reactions), then `mechframe upgrade kernel` if the site's kernel predates the `content.comments` slot and page parts. A thing takes comments once its module gives it through `refs.py` and its public page draws `<CommentParts type id />`: blog 0.1.9's posts do. Replies by mail need the site's mail set up; nothing needs a key or a third-party account.

## Extension points

- A module's things take comments once it gives them through `refs.py` (with `open` for its own switch) and its page draws `<CommentParts type id />` from `@/kernel`, and its server copy names the thing (`server_copy.Page(thing=...)`).
- `public.py` holds nothing in 0.1.0.

## Known limits

- No @mentions, no editing or deleting one's own comment, no undo on the queue, no bulk actions, no pictures beside names, and no live updates (the contract's §6).
- Staff's first comment waits as anyone's does: the board's "anyone's first comment".

## Its tests

`tests/backend` holds the rules on the database against a made-up refs source: who waits and why, what's held, the spam memory, replies, Top, removal, the mails and the links, the queue, the page part, prune, export and erase; `tests/contract` every route over HTTP, with blog's posts as the things; `tests/web` the section, the form, Report and Comments to approve; `tests/e2e` a guest's comment approved and shown, and a member's first and second.

## Source and license

New code for MechFrame, from the module plan's §9 and VM Website's Post, AdminComments and AdminDashboard boards; the confirmation and its token follow campaigns'. The owner's code, proprietary.
