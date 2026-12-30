# 0149: a module reads the site as a visitor gets it, and `seo` shows what it finds

- **Date:** 2026-12-30
- **Status:** Decided; applied with its PR. The owner rated the module Must on 2026-12-29 and asked for it to be built on 2026-12-30.
- **Context:**
  - The kernel writes each public page's head, words, sitemap, `robots.txt` and `llms.txt` (decision 0041), and editors have a search title and description. Nobody could see how it came out, page by page: a page with no description, two with one title, a link shared as bare words.
  - A module can't read another module's page. `server_copy.preview` answers for a thing by its type and id, not for an address, and not for the site's own pages.
  - A jobs worker of its own process never knew the site's pages at all: `create_worker` took the modules and options only.
- **Decision:**
  1. **`server_copy.listed(db)` and `server_copy.read(db, path)`**: every page the sitemap lists, and what the site answers a visitor at an address now: a page with its head and words as served, a file, a page behind a sign-in, a move, nothing, or a failure. The shell answers through the same code (`server_copy.look`), so the two can't disagree. No request is made: a site asking itself over the network needs an address, a free worker and a way past any wall in front of it.
  2. **`create_worker(site=)`** gives a worker of its own the site's pages. Without it, `listed` and `read` raise `NotServed` rather than answer for half the site.
  3. **`server_copy.py`'s `PICTURES`**, a `server_copy.Pictures`: the picture a module made for a page with none of its own. It stands in the head before the site's card, and never over a page's own. A failure leaves the card.
  4. **`server_copy.editors(db, paths)`** finds where a page is written, through what modules already give site search and versions, so no module lists its editors twice. `server_copy.hidden()` says whether the site asks not to be indexed.
  5. **The module `seo`** looks at every listed page, names what's missing and links to where it's fixed (`dev plans/contracts/seo.md`).
- **The choices that are easy to change later:**
  - *It doesn't rewrite.* A second place to type a page's title would fight the editor's own field.
  - *Pictures are drawn from the title, with no AI:* free, and the same every time.
  - *The switch that makes one for every page starts off.* A new picture on every shared link is a look, and looks are the owner's.
  - *No score.* Ready, or what's missing.
- **Alternatives:**
  - *Read the site over HTTP:* it would test the host too, and would need the address, a way past a password in front, and room in the pool while the site asks itself. `link-check` asks other sites; this one has no need to.
  - *Each module says what its pages lack:* every module would write the same checks, and a site's own pages would have none.
- **Consequences:**
  - `read` runs each page's code as a visit does, one at a time, in a savepoint. A look at 5,000 pages takes minutes in a worker, never in a request.
  - The site template's `worker.py` passes the site's pages now. A site made before adds one argument, which `mechframe upgrade` offers.
  - The spec is 1.14, a minor. The kernel is `0.1.0-dev.19`. (1.13 and `0.1.0-dev.18` are decision 0148's.)
- **See:** SPEC 6, 7 and 9; `kernel/backend/kernel/server_copy.py`; `kernel/tests/test_site_reads.py`; `modules/seo/MODULE.md`.
