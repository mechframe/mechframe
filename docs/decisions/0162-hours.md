# 0162: a place's hours are worked out in its own time zone, which the module keeps

- **Date:** 2026-12-31
- **Status:** Decided; applied with its PR. The owner rated the module Must on 2026-12-30 and picked it to be built next on 2026-12-31.
- **Context:**
  - A site for a shop, a studio or a cafe has nowhere to say when it's open but a page's text, where nothing can work out "open now" and a holiday means editing twice.
  - A MechFrame site has no time zone of its own: every time on it is the reader's (decision 0158). Hours read that way are wrong for anyone elsewhere, and "today" ends at the wrong midnight.
  - `booking`, `walk-ins` and `pickup`, later in the roadmap, all need to know when a place is open.
- **Decision:**
  1. **The module `hours`** (`dev plans/contracts/hours.md`) keeps the week, the days that aren't like it, and the place.
  2. **The time zone is the place's, kept by the module,** and every time is worked out in it, on the server. The page shows the server's words.
  3. **Hours belong to the day they start on,** so Friday's 6 PM to 2 AM is Friday's whatever Saturday says. Only "Closed today" cuts what's open at once.
  4. **The shortest run of days wins:** Christmas Day inside "Winter hours" needs no undoing of either.
  5. **`hours.public`** gives other modules the open stretches as moments, so none of them reads a week or a time zone.
  6. **`tzdata` is in `requirements.txt` for Windows alone.** Python reads the time zones from the machine, and Windows has none where it looks. Linux and macOS do.
- **The choices that are easy to change later:**
  - *"Closed today" ends by itself at midnight,* so nobody has to remember to turn it off.
  - *"As usual" is an answer too:* people wonder about Christmas Eve, so the page says it.
  - *US holidays are asked about, never filled in:* a cafe may be open on Labor Day and shut the week after.
  - *Editors may change it,* since they're often who's at the counter.
- **Alternatives:**
  - *A time zone for the whole site, in the kernel:* nothing else needs one yet, and a site with two places would need two. If one comes, this module can start from it.
  - *"Open now" worked out in the browser:* the rules would be written twice, and a phone with the wrong clock would be wrong.
  - *Holidays from a package or a service:* fifteen US days are thirty lines, and no other country's are asked about.
  - *Writing to a Google Business Profile:* it wants Google's approval and a sign-in of its own. That's `google-business`, on the roadmap.
- **Consequences:**
  - Nothing new in the kernel or the spec.
  - A page left open asks again at least every five minutes: one small read.
  - Search engines read the page when they like, so what changes today reaches them late.
- **See:** `modules/hours/MODULE.md`; `modules/hours/backend/hours/when.py`.
