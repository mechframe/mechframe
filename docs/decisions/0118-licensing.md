# 0118: licensing 0.1.0, beats sold under agreements that never change

- **Date:** 2026-12-28
- **Status:** Decided; applied with its PR. The owner approved `dev plans/contracts/licensing.md` with changes: three licenses only, no limits on use, one beat a checkout, and a "request a license" form in the first version. What differs from the contract is below.
- **Context:** The site sells beats. Each sale is a contract, so what a buyer accepted has to be provable years later, whatever staff edit since, and an exclusive can be sold once. payments' events come at least once and in any order (decision 0036).
- **Decision:**
  1. **What's accepted is what's sold.** The agreement is rendered for the buyer and answered with its SHA-256. The checkout renders it again and refuses another hash, then keeps the words. The license copies them, with the beat's title as it was. Nothing is filled in again after the payment: a job makes the PDF once, from the words kept.
  2. **A template is filled, never run:** `{{ field }}` by name, in one pass, each value on one line. No template language. A `[LAWYER: …]` mark keeps it from being made active.
  3. **Tiers and templates are versioned rows.** A save adds a version, and a partial unique index keeps one active for each key. There's no column for a limit on use.
  4. **An exclusive locks its beat** (`FOR UPDATE`, a lease `FOR SHARE`) and holds it for payments' 31 minutes. The first payment heard wins; a partial unique index is the last guard; the loser's sale is `lost`, refunded in full.
  5. **A refund heard before its payment** marks the sale refunded, so the payment issues nothing.
  6. **The PDF is ReportLab's** (5.2.0, BSD, pure Python), set in Inter, shipped with the module because a server has no fonts to rely on.
- **What differs from the contract:**
  - A beat's `status` is the kernel's lifecycle columns and `sold_exclusive_at`; the admin's five states are read from them. A withdrawn beat is one published before and hidden now.
  - The index is `uq_licensing_license_one_exclusive`, named as the repo names its indexes.
  - It requires `media` too, for covers.
  - A sale has a fifth status, `lost`, and a request a `held` reason, for one that looks like spam.
  - A license paid with a test card is checked as `test`, so a trial never passes for a real one.
- **Alternatives:**
  - **Rendering the agreement when it's paid.** Rejected: a price or a clause saved in between would sell words nobody accepted.
  - **HTML to PDF in a browser, or WeasyPrint.** Rejected: a browser on the server, or native libraries the site's image doesn't have.
  - **Jinja templates.** Rejected: staff would be writing code that runs on the server.
  - **Selling through shop's cart.** Not taken (the owner): a cart has one buyer and many lines, and each license needs its own agreement accepted.
- **Consequences:**
  - ReportLab requires Pillow, so decision 0116's "no pinned package needs Pillow" no longer holds. Its installed code was searched and doesn't use `ImageMath`, the part the allowed advisory is about, so that entry stands.
  - ReportLab's package carries a GPL font, DarkGarden, that nothing here uses.
  - pypdf (BSD-3-Clause) reads PDFs back in the tests, and `types-reportlab` types it; both are for development only.
- **See:** `modules/licensing/MODULE.md`; `modules/licensing/backend/licensing/sales.py` and `terms.py`; decisions 0036, 0052, 0080, 0086, 0088 and 0116.
