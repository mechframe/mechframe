# Changelog

## 0.1.10

- Added: what becomes of its people in a test copy of the site (`privacy.py`'s `MADE_UP`, hook 21, decision 0168): what people wrote and guests' names and addresses are made up, and a guest's link doesn't come along. Every comment stays where it was.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.39` or later, so upgrade the kernel first.

## 0.1.9

- Fixed: a guest's link to stop replies, its page and a mail app's one click work while comments are switched off on Features (decision 0159). They answered Page not found.
- Fixed: a guest who stops replies while one waits in the mail queue isn't sent it. The site's email log says why.
- **To upgrade:** copy the module's files again over the site's. No migration, and no address or answer changes. It needs the kernel `0.1.0-dev.27` or later, so upgrade the kernel first.
- Tests: each seen failing first.

## 0.1.8

- Changed: the words under the pointer, and the check beside a comment that's waiting, take the theme's `ext.accent-text` where it names one, else the accent as before. Machined Dark, new with the kernel's `0.1.0-dev.18`, names it: its accent is a button's fill, 3.8:1 as small words on its page. In every other theme nothing changes.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.

## 0.1.7

- Changed: the two emails to a guest carry their own names, `comments.guest_confirm` and `comments.guest_reply`, so a site's email log can say what they were (the kernel's hook 14, decision 0128). Their words are as they were. It requires the kernel `^0.1.0-dev.14`: run `mechframe upgrade kernel` first. No migration.

## 0.1.6

- Fixed: a comment that fails with nothing the site worded still says "Your comment didn't post. Try again in a moment." The kernel's client words those failures itself now (the connection dropped, or a host's page came back instead of the site's answer), and its words don't say that the comment, still in its box, didn't post (VM Website's KS17, the owner's pick, 2026-12-25). A refusal the site words itself shows as it did. Copy the module's files again, with the kernel's; on an older kernel nothing changes, and there's no migration.
- Tests: a dropped connection, a host's 502 and a proxy's 413, each seen failing first.

## 0.1.5

- Changed (decision 0105, `dev plans/contracts/kernel-people.md`): members' names and badges are read through the kernel's public `kernel.people`, not the kernel's own account and role tables, so the kernel may change them without breaking this module. It requires the kernel `^0.1.0-dev.2`, the first build with `kernel.people`: run `mechframe upgrade kernel` first. No answer changes.

## 0.1.4

- A reported comment tells the kernel's Moderation queue what it is, "A comment on [its thing's title]", and a guest's name (`moderation.Item.what` and `author_name`, decision 0078).

## 0.1.3

- VM Website's take of 0.1.2 (Dev 36, against canvas 137's Post board): the form note's Sign in in the words' colour (`--mf-color-text`, the board's #C8CEDD), not the note's muted one (E2). E3 closed.

## 0.1.2

- VM Website's take of 0.1.1 (Dev 35, against canvas 135's Post board): the form note's Sign in in the note's own colour, whatever colour the site gives links, underlined 5px below (E2); More comments' words in the site's 1.55 line, 24.8px (E3).

## 0.1.1 (2026-11-29)

- To VM Website's boards (its board check of comments 0.1.0, take 175; the owner's call that the board wins, but for the queue's "on [Post title]", which stays a link). Checked by `tests/e2e/boards.spec.ts` in both themes at 1440 and 390, which failed on every item before the fix.
  - **Post's section (C1 to C16):** the page's look, drawn by comments itself: the article's 760px column with 40px either side (20px on a phone); the page's display h2; Top and Newest 44px at 15px; the site's fields (the kit's large field) and a 50px Post comment; the body's words for labels, Email me replies and a removed comment; the notes 15px; a 46px picture with the person drawn in it; the badge a filled tag; Reply and Report 40px, 14px at 600 in the body's colour; More comments the site's secondary button; "Comments are closed." a box where the form was; the waiting line in the strongest colour, the accent's check before it.
  - **Report this comment (D1 to D7):** the kit's Dialog in the page's look: the panel's colour at a 24px radius, 28px in and 16px from a phone's edges; the display title; the reasons in two columns (one on a phone); "(optional)" beside the note's label, not a hint under it; Report and Cancel 50px; its problem line 15px.
  - **Comments to approve (A1 to A7):** the card 18px in, its rows edge to edge with a line above each; Guest and Member outlined; "on …", the reason and the note under the card 13px; the tabs 22px under the note that comments wait; on a phone, the reason under the name.
  - **The reply-by-email pages (L1 to L3):** Confirm's 760px column, full bleed, the display heading, a 54px button and the accent's check once done; with no link, "Open the link in the newest email to confirm." (or "to unsubscribe.").
- **B1:** another sort keeps the shown comments until its own have loaded, so the page under them stays put.
- **S1:** the server copy says what the section says to a signed-out reader: its heading and the form's note, or that comments are closed, or Sign in to comment, even with no comment shown; each comment's name, badge and date ("March 3, 2026") in one paragraph, as the page draws them.
- **D8:** the kit's `TimeAgo` writes a date in US order, "March 3, 2026", past four weeks and in every title (the owner, 2026-11-29).
- reactions 0.2.1 draws the heart beside Reply and Report to match; comments still takes reactions `^0.2`.

## 0.1.0 (2026-11-28)

- Comments (`dev plans/contracts/comments.md`, decision 0069): approved comments under any module's live thing, named by its content type and id through item references; Top or Newest, replies one level in; a guest's comment and anyone's first waiting on Comments to approve, with Approve, Don't publish and Spam; held text kept in Spam; reactions' heart on each; reports to the kernel's moderation queue; replies by mail, a guest's once their address is confirmed; the post's server copy holding its comments; the Dashboard's count of the waiting; export and erase.
- The kernel's `content.comments` slot and `CommentParts`, `refs.Ref.open`, page parts (`server_copy.Part`, `Page.thing`), and the kit's `TimeAgo` (decision 0069).
