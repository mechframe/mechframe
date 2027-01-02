# 0168: a test copy of a live site has its content, none of its people, and nothing leaves it

- **Date:** 2027-01-02
- **Status:** Decided; applied with its PR. The owner rated the module on 2026-12-30 and asked for the roadmap's next modules on 2027-01-02.
- **Context:**
  - An update is tried on a site made of seeded content, and then meets the real one: ten years of posts, an order with no address, a title 300 characters long.
  - A plain copy of a live database is every customer's name, address and message on a second server that nobody watches as closely.
  - A copy started with the live site's variables mails its customers, charges their cards, posts to its channels and empties its bounce mailbox.
- **Decision:**
  1. **Each module says what becomes of its people:** hook 21, `privacy.py`'s `MADE_UP`, a stand-in for each column that could hold words (SPEC 1.34). Every such column is named, the kept ones too. One that isn't stops the copy, and MechFrame's own tests.
  2. **They're made up on the live site's own server,** in a database of its own beside the live one, before anything leaves. Tables whose rows are of no use in a copy, such as sessions, links and logs, aren't read at all.
  3. **One person is one made-up person** in every table, by a salt that's thrown away with the copy.
  4. **What makes it a copy is a row in its database,** not a variable, so a copy started with every one of the live site's variables still knows. On one the kernel sends no mail, changes nothing in the live site's buckets, tells search engines to stay out and says what it is on every page. A module that changes anything else outside asks `copies.quiet()` first.
  5. **The module `test-copy` is a command,** `python -m test_copy make`, and never a button, for the reason a restore is one (0127): it reads the whole database.
- **The choices that are easy to change later:**
  - *What people wrote is made up too,* at the same length: a comment, a chat message, a contact form's words. Nobody can say who is named in them.
  - *The site's own words stay as they are:* posts, pages, members' public pages and credits, a real name in one included. The command says where one of its people's addresses still stands in them.
  - *Ids and dates are the live site's,* so that a page or an order that goes wrong there can be found here.
  - *2 GB at most* unless the command is told otherwise: the live server needs that much room again while it's made.
- **Alternatives:**
  - *Look for what reads like a name or an address and change that:* it misses, and nobody hears that it did.
  - *Copy everything and make people up on the copy's server:* then the real ones were there.
  - *A list kept in the module:* it goes out of date with the next module's next column. Whoever adds the column is who knows.
  - *A variable that says it's a copy:* it's forgotten once, and the customers hear of it.
  - *Content alone, no people:* a shop with no orders and a blog with no comments isn't where updates go wrong.
- **Consequences:**
  - A module that adds a column for words names it in `MADE_UP`, or its own tests fail.
  - All 22 modules that keep something about people say what becomes of it, each up a patch.
  - Every site's database gains one empty table, `kernel_copy_mark`, and each process reads it once a minute.
  - The spec is 1.34, a minor. The kernel is `0.1.0-dev.39`.
- **See:** SPEC 4, 6, 7 and 10; `kernel/backend/kernel/made_up.py` and `copies.py`; `kernel/web/src/app/TestCopy.tsx`; `modules/test-copy/MODULE.md`.
