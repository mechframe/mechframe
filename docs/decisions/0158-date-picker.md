# 0158: A day or a time is picked from plain choices, and always says whose it is

- **Date:** 2026-12-31
- **Status:** Proposed with its PR, for the owner's yes. The owner rated the part a must (2026-12-30).
- **Context:**
  - Twelve modules asked for a date or a time in the browser's bare field, sixteen in all. Only campaigns, social and featured said whose time zone it was in.
  - Only featured refused a time the clocks skip; the rest saved it an hour on. A time gone by was sent to the server to be refused.
- **Decision:**
  1. **The kit has `DatePicker`, `isoOf`, `localOf` and `timeProblem`** (`dev plans/contracts/date-picker.md`). SPEC 1.26 names the picker in section 6's UI kit row; kernel 0.1.0-dev.31.
  2. **Plain choices first,** the browser's own field under them, then what's picked in full, the weekday with it.
  3. **A time always says its zone,** the reader's own, by the name it has on that day.
  4. **It hands up only what can be used,** and says why otherwise.
  5. **The twelve move to it,** and need the kernel build it came in.
- **Alternatives:**
  - *A calendar of our own:* the browser's works by keyboard, by finger and in every language already.
  - *Typed words, "next Friday at 9":* it has to guess, and a wrong guess sends a newsletter.
  - *A site's own time zone:* a real wish, but it changes what every saved time means on screen, and is its own decision.
- **Consequences:**
  - A new field that asks when gives a label and a value.
  - A site's boards that draw one of the sixteen need drawing again. Sites that update themselves hold those modules for their owner.
- **See:** `kernel/web/src/ui/DatePicker.tsx`; decision 0107, US dates.
