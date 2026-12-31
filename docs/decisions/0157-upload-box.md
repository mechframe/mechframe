# 0157: Files go in through one box, and one bar says how far they've got

- **Date:** 2026-12-31
- **Status:** Proposed with its PR, for the owner's yes. The owner rated the part a must (2026-12-30).
- **Context:**
  - Twelve places in the admin take a file, nearly all by a button alone. Only galleries took a dropped one, and none a pasted one or a phone's camera.
  - Four modules had each built the same bar, with the same words for a dropped connection and the same care that a screen reader hears them.
  - A file dropped anywhere else on an admin page is opened by the browser in the page's place, and what was typed is lost.
- **Decision:**
  1. **The kit has `UploadBox`, `UploadBar` and `fileSize`** (`dev plans/contracts/upload-box.md`). SPEC 1.25 names them in section 6's UI kit row; kernel 0.1.0-dev.30.
  2. **The box takes files and sends none.** `sendFile` (decision 0115) sends them, and goes on when a connection drops.
  3. **It takes a file chosen, dropped, pasted or, on a phone, photographed,** and says by name what it left out.
  4. **While a box is on the page a file dropped beside it does nothing.**
  5. **Media's picture window, galleries and downloads take the box; media, discography, featured and licensing the bar.** They need the kernel build it came in.
- **Alternatives:**
  - *A box that sends too:* every module's ticket, finish and refusals differ, so it would be all options.
  - *An upload library:* the hard half, sending in parts and going on, is the kernel's already.
  - *Drop and paste on the whole admin:* a page with two places for a file couldn't tell which was meant.
- **Consequences:**
  - Every editor that opens media's picture window gets the camera, drop and paste at once.
  - A site's boards that draw the picture window, an album's editor, Add a file or a beat's files need drawing again. Sites that update themselves hold those modules for their owner.
- **See:** `kernel/web/src/ui/UploadBox.tsx`, `kernel/web/src/uploads/send.ts`.
