# 0077: A read may make the rows the site's code names, so named players exist without a seed

- **Date:** 2026-11-30
- **Status:** Decided, amending SPEC 7's "Nothing changes state on GET" for this one case. The owner approved the behaviour on 2026-11-29 with `dev plans/contracts/video-and-players.md` §2 G ("Players' reads and saves make each named player's row that's missing"); CodeRabbit on #186 found that neither the contract nor decision 0082 amended SPEC 7. Applied with #186, featured 0.2.0.
- **Context:**
  - VM Website's ask P2: the players a site's code names (hook 12, decision 0082) must exist on a fresh database with no seed, since the site's pages draw them and no one should have to make them by hand.
  - SPEC 7 says nothing changes state on GET, so a link, a prefetch, a retry or a page another site opens can't change what a site holds.
  - featured's admin reads (`GET /admin/slots`, `/admin/slots/{key}` and `/admin/slots/{key}/pick`) run `name_players` first: it makes each named player's missing row (`INSERT ... ON CONFLICT DO NOTHING`), brings its `accepts`, `kinds` and `shows_on` from the code, and takes `shows_on` from a row the code stops naming, each audited with no actor (`named_by_site`).
- **Decision:**
  1. **A GET may make, or bring up to date, rows the site's code names through its options** (`SITE_OPTIONS`, decision 0082), and nothing else.
  2. **On four conditions:**
     - nothing in the request decides what's written: any read writes the same, which is what the code says;
     - it's idempotent: a second read writes nothing, and a test shows it;
     - each change is audited, with no actor;
     - the route's access is unchanged: only an admin read writes. A public read answers what the code names without writing (featured's live read answers a named player with no row as empty).
  3. Every other GET still changes nothing.
- **Alternatives:**
  - **A start hook,** making the rows when the app starts. Rejected: the kernel gives modules no start hook. A new one for one module would be a kernel hook of its own, and its start would run in every process, the seed and the owner's link among them, before migrations on a new database.
  - **A POST that Players sends as it opens.** Rejected: the same write, with a route more. The API would answer no named players until something called it, so an agent's read of a fresh site would find none.
  - **Answering the named players from the code without writing, and making each row at its first save.** Rejected: a player's version, types and kinds would come from two places, the row and the code, and a save would meet a conflict the code made rather than a person.
- **Consequences:**
  - SPEC 7's routes rule names this case and this decision.
  - featured 0.2.0's three admin reads commit after reading (`router.py`).
  - A module that wants the same meets the same four conditions and names this decision.
- **See:** decision 0082; `dev plans/contracts/video-and-players.md` §2 G; featured's `MODULE.md`, "Players the site names".
