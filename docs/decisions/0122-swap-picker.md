# 0122: swap-picker, a choice whose allergen line is a person's, and never worked out

- **Date:** 2026-12-29
- **Status:** Decided. The owner asked for the module on 2026-12-29; it's built on the contract's recommended answers (`dev plans/contracts/swap-picker.md` §8), and merged on the owner's yes the same day (#329). Applied with swap-picker 0.1.0, after the kernel's `0.1.0-dev.12` (decision 0125).
- **Context:**
  - A site that shows food wants a section where a visitor picks a base or a swap and sees what it looks like, what it changes and what's in it that people react to.
  - An allergen line that's wrong, blank or out of date can hurt someone. A page that works one out from parts is right only while every part's own line is.
  - The site's design draws the section its own way, and staff change what's in it from a phone.
- **Decision:**
  1. **Each choice's allergen line is written by a person,** for everything in what the visitor would get with that choice. The module adds none together, takes none away, offers no ready-made words, and reads an empty one as missing, not as "none". A picker with a blank one can't go live, and a live one can't be saved with one.
  2. **A choice may be something else on the site, by item reference** (hook 11), and that thing's own line (`Ref.caution`, decision 0125) shows beside the choice's in the editor and as it goes live. The module compares nothing: a dish's line covers all its versions, so the two are meant to differ. It requires no module that shows things.
  3. **A live picker is flagged, not taken down, when such a thing changes** (`Ref.changed`). What's kept is the thing as it stood on the approver's screen, so the body of a publish says what they saw, and a change made while they were reading flags it again.
  4. **The site's code names the places** (hook 12), since a page of its own draws each, and gives the colors and renders with the fields `dishes` takes. A picker whose place the code drops is still listed, to be taken down and deleted.
  5. **`useSwapPicker` draws nothing.** It gives the props that make buttons and a panel a radio group a keyboard and a screen reader can use, so a site's own design gets that right without writing it. `SwapPicker` is a plain one for a site with no design yet.
  6. **One choice at a time.** Two at once (a base and a swap) would mean adding allergen lines up, which item 1 refuses.
  7. **Two permissions,** as `dishes` splits them: drafts for admins and editors, what's on the site for owners alone until they give it to a role.
  8. **No field holds an amount or a ratio,** and an unknown field is a 422, as in `dishes`.
- **Alternatives:**
  - **Allergens as a list to tick.** Rejected: it says nothing of a shared kitchen or a named nut, and an unticked box reads as a promise.
  - **Taking the line from the dish.** Rejected: a dish's line covers every version, and the choice's must be true of one.
  - **Drawing the pickers from `dishes`' versions.** Rejected: a choice has a picture, notes and a color of its own, and a site may want a picker with no dishes on it.
  - **Taking a picker down by itself when a dish changes.** Rejected: a changed word on a dish would empty the home page. Whoever answers for the line decides.
- **Consequences:**
  - A new place is a deploy: a page has to draw it.
  - Two lines may speak of one food. The module keeps them side by side and says when one may be stale, and a person keeps both right.
  - The public read is cached for a minute, so a picker taken down can show for up to a minute more, as other modules' reads do.
- **See:** `modules/swap-picker/MODULE.md`; decisions 0072, 0082, 0124 and 0125.
