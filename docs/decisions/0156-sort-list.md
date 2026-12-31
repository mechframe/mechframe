# 0156: Rows are put in order by one list, that a finger can drag

- **Date:** 2026-12-31
- **Status:** Proposed with its PR, for the owner's yes. The owner rated the part a must (2026-12-30).
- **Context:**
  - Dishes, roster, featured and community had each built a list in an order of its own on the browser's drag and drop. A finger can't work that: on a phone only the Move up and Move down buttons did anything, and community's channels had none.
  - Each kept its own rules for the arrow keys, the row's look while it's held, and what it says when it's saved.
- **Decision:**
  1. **The kit has `SortList`** (`dev plans/contracts/sort-list.md`). SPEC 1.24 names it in section 6's UI kit row; kernel 0.1.0-dev.29.
  2. **It runs on pointer events,** so a finger, a pen and a mouse go one way. A finger drags by the grip and scrolls everywhere else.
  3. **Move up and Move down are always there,** in the row or one press away on its grip.
  4. **The page saves the order.** The kit hands up each move and says it to a screen reader.
  5. **The four move to it,** and need the kernel build it came in.
- **Alternatives:**
  - *A drag library:* it does grids and moves between lists too, which no list here needs, for tens of kilobytes on every admin page.
  - *The browser's drag and drop with a stand-in for touch:* two ways of dragging to keep right.
  - *A long press on the row, for a finger:* it takes the press that selects words and opens menus, and nothing says it's there.
- **Consequences:**
  - A new list in an order of its own gives its rows and an `onMove`.
  - A site's boards that draw the four lists need drawing again: a row looks lifted while it's held, and its dots take a finger's 44px on a phone. Sites that update themselves hold those modules for their owner.
- **See:** `kernel/web/src/ui/SortList.tsx`; WCAG 2.2's 2.5.7, Dragging Movements.
