# 0125: A Ref may carry words of caution, and when its thing last changed

- **Date:** 2026-12-29
- **Status:** Decided; applied with its PR. It adds to decision 0072 (hook 11).
- **Context:**
  - Two modules being drawn up show another module's thing beside words of their own: swap-picker offers a version of a dish as a choice, and nutrition-facts holds figures for one (`dev plans/contracts/`, each with its module).
  - What a dish contains is its own module's to say, in one line that person signs off. A choice that offers the dish without that line can mislead someone with an allergy, and a copy of the line typed again goes stale without a word.
  - Figures and "what changed" words are written about a thing as it was. When its people change it, nothing tells whoever wrote them.
  - `refs.Ref` is all one module knows of another's thing. Reading the owning module's `public.py` instead would make each of these require it, and neither needs it otherwise.
- **Decision:**
  1. **`refs.Ref` gains `caution`,** a line of plain text or None. It's the owning module's own words, never the pointing module's to edit or keep. A module that offers the thing as a choice SHOULD show it with the thing; one that only names it and links to its page, where the words are, MAY leave it out, and so MAY a list on the admin. It's SHOULD, not MUST, so every module from before still meets the contract.
  2. **`refs.Ref` gains `changed`,** a time with its zone or None: when the thing's people last put it right, such as its sign-off. The owning module moves it when what the thing is changes, not on a new order or a save that changes nothing, and answers None while nobody has signed it off. A `Ref` refuses a time without a zone.
  3. **A module that wrote something about a thing** keeps the `changed` it saw, compares for difference and not for later, and asks its own admins for another look. It MUST NOT hide or change what it wrote by itself.
  4. **Both are optional.** A source that gives neither, and a module that reads neither, work as before. No table, route or migration of the kernel's.
  5. **The kernel is `0.1.0-dev.12` and the spec is 1.1,** a minor: it adds, and breaks nothing. A module that gives or reads either requires `^0.1.0-dev.12` (`tests/test_kernel_requires.py`).
- **Alternatives:**
  - **Requiring the owning module.** Rejected: hook 11 is there so neither requires the other, and each would then serve one kind of site only.
  - **An event when a thing changes.** Rejected: each module would need a contract for every type it may point at, and a module that was off would miss it. A time compared on read can't be missed.
  - **A bag of extra fields on `Ref`.** Rejected: nobody could say what's in it, and a module would come to depend on another's keys.
  - **Putting the caution in `line`.** Rejected: `line` says what the thing is, and is cut short in places. A caution isn't.
- **Consequences:**
  - A module whose things need a caution gives it once, and every module that offers them shows the same words.
  - A site takes the kernel before a module that needs this; `mechframe add` refuses the module on an older one.
- **See:** `kernel/backend/kernel/refs.py`; SPEC sections 6 and 7; decisions 0069, 0072, 0081, 0092 and 0102.
