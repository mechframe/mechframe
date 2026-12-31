# 0155: One window finds any of the site's things

- **Date:** 2026-12-31
- **Status:** Proposed with its PR, for the owner's yes. The owner rated the part a must (2026-12-30).
- **Context:**
  - Eight modules had each built a window, or a search in a card, to find another module's thing: blog, discography, episodes, featured, nutrition-facts, roster, shop and swap-picker. Five of them were the same 130 lines with other class names.
  - Most asked for the kind of thing first, then searched it alone, with a Search button; three searched as it was typed.
  - Every fault found in one (a failed next page that took the list away, say) had to be fixed in each.
- **Decision:**
  1. **The kit has `ItemPicker`, a dialog, and `ItemSearch`, what's in it** (`dev plans/contracts/item-picker.md`). SPEC 1.23 names them in section 6's UI kit row; kernel 0.1.0-dev.28.
  2. **It searches every kind the place takes at once,** five of each, with a chip for each kind.
  3. **The module gives `find`,** one page of one kind from its own route. The kit calls no address of its own.
  4. **The eight move to it,** and need the kernel build it came in.
- **Alternatives:**
  - *A kernel route over every module's things:* it would need its own rule for who may see what, where each module's route has one already. `site-search` (wave 1) may want one.
  - *Only the box, leaving the windows:* the windows are where they differed.
  - *Moving media's picture window too:* a picture is uploaded and described there, which no other thing is.
- **Consequences:**
  - A new module that points at another's thing gives a `find` and a title, and draws nothing.
  - A site's boards that draw one of the eight windows need drawing again. Sites that update themselves hold those modules for their owner.
- **See:** `kernel/web/src/ui/ItemPicker.tsx`; hook 11 (decision 0072).
