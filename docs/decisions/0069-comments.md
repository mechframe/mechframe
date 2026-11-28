# 0069: Comments, discussions under any module's live thing, moderated in one place

- **Status:** Decided. The owner approved `dev plans/contracts/comments.md` as recommended on 2026-11-28, its seven questions answered as recommended. Applied in its PR.
- **Context:**
  - Step 3 of the Vibrant Mindz site goes on with comments under blog's posts (module plan §9). VM Website's Post board draws the section: Top or Newest, a guest's form, each comment's heart, Reply and Report, one level of replies, "This comment was removed." keeping its replies, More comments. Its AdminComments board draws Comments to approve: a guest's comment and anyone's first wait there; its AdminDashboard board counts them.
  - Reactions (decision 0068) already puts a row under any module's live thing through item references and a props slot. The kernel has reports, filters and a staff queue (decision 0039), notifications (decision 0038) and a bot check for public forms (hook 5).
  - Blog must stay usable without comments, and comments shouldn't need code for each module it serves (SPEC 7).
- **Decision:**
  1. **The thing is named by its content type and id,** asked through `kernel.refs` as reactions does, and the web's section fills a new props slot, `content.comments`, drawn by `<CommentParts type id />`. Blog 0.1.9 draws it after the article. Neither module imports the other.
  2. **`refs.Ref.open`** (true by default): whether people may respond to a thing now. Blog gives its post's "Allow comments" there; a closed thing keeps its comments and takes no more (§8, 6).
  3. **Page parts:** `server_copy.Page(thing=(type, id))` names what a page is about, and a module's `server_copy.py` `PARTS` (`server_copy.Part.words`) adds words to it while the module is on, each read in a savepoint so a part that fails leaves the page. Comments adds the newest 50 approved comments and their replies, so crawlers read them with the post (§8, 5).
  4. **Each comment's heart is reactions' `love`,** drawn small by `ReactionParts`' new `keys` and `small`, and Top sorts by it through reactions' `public.py` `counts`; so comments requires reactions `^0.2` (§8, 1). A page's hearts are read at once (reactions' `web/public.ts`, `primeReactions`), not one read per comment.
  5. **Who waits:** every guest's comment, and anyone's first until one of theirs has shown, staff's too, as the board says "anyone's first comment". Held text (the bot check, the kernel's filters, too many links, or someone staff last marked as spam, §8, 3) goes to Spam with its reason, never dropped, and a guest is answered the same either way.
  6. **Replies go one level** (§8, 2): a reply to a reply answers its top-level comment.
  7. **Replies by mail:** a member's through the kernel's notification `comments.reply`; a guest's only once they've confirmed their address by a link, mailed when their first such comment is approved, at most once a day, each reply with a one-click unsubscribe (§8, 4).
  8. **Reports** go to the kernel's own route and queue as `comments.comment`; hide and delete leave "This comment was removed." while approved replies hang on it, and take the comment away otherwise.
  9. **The kit's `TimeAgo`** draws a time in words, the full date in its title.
- **Rejected:**
  - **Comments' own likes:** a second reactions, with its own rate limits and rules.
  - **Blog listing comments in `requires.modules`,** or calling a comments `public.py` from its server copy: a blog would need comments.
  - **A confirmation mailed when a guest ticks the box,** before staff see the comment: a held comment could mail anyone's address. It's mailed when the comment is approved.
  - **Staff's comments shown at once:** it would need the kernel's permission check in a module, and the board says anyone's first waits.
  - **A learning spam filter,** and changing the board's words: the spam memory makes "Spam teaches the filter" true in a small way.
- **Consequences:**
  - SPEC 6 gains `refs.Ref.open`, `server_copy.Part`, `Page.thing` and `InstalledModule(page_parts=)`; SPEC 8 the slot `content.comments`, `CommentParts`, `ReactionParts`' `keys` and `small`, and `TimeAgo`; SPEC 9 page parts; `schema/module.schema.json` the slot's name.
  - Reactions 0.2.0 gains `public.py`'s `counts`, `web/public.ts`'s `primeReactions` and a row's `keys` and `small`; blog 0.1.9 its `open`, its page's `thing` and `CommentParts`.
  - Any module's things take comments with a refs source, `CommentParts` on its page and `thing` on its server copy.
  - A site takes it with `mechframe add reactions` then `mechframe add comments`, and the kernel's parts with `mechframe upgrade kernel`.
