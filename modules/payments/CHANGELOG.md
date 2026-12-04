# Changelog: payments

## 0.1.3

- Fixed (VM Website's board check, PY3 and PY5, the owner's picks): Open it is outlined while it waits and primary once every earlier step is done, so the page's one primary button is the next step's, as the AdminPayments board draws it. Sales tax's switch is labelled as Currency's field is, in the theme's meta size, muted, at 400, so the money settings' card has one label style; the switch and its note are as they were.
- Fixed (PY9, the owner's pick): the cards sit 20px under the alert, the board's, as the grid's columns are apart; they were 16px.

## 0.1.2

- Fixed (VM Website's board check of 0.1.1, PY7): a provider's name, Stripe and PayPal, is in the page's own text colour again, as the AdminPayments board draws it; 0.1.1 set it to the softer `--mf-color-text`. It keeps 0.1.1's 14px.

## 0.1.1

- Fixed (VM Website's board check of 0.1.0, PY1 and PY2): Marketplace › Payments matches its AdminPayments board. The small text is the theme's `type.small` set as a whole `font`, no longer an invalid `font-size` that left it at 16px: a step's line and a provider's name 14px, the steps' count, a step's mark and a provider's line 13px, the money settings' note 12px. The spacing: the grid's columns 20px apart, a step's mark 14px from its words, a step's title 3px above its line, a provider's name 2px above its line, 4px below the progress bar, and the side column's cards 18px inside and 16px apart. Then the owner's yes to one more: the money settings' note 10px under its form.

## 0.1.0

- New (`dev plans/contracts/marketplace.md` §2 A, decision 0086): Stripe's hosted Checkout for any module through `payments.public` (`start`, `checkout`, `details`, `refund`, `connected`, `is_open`, `currency`, `seller`); Stripe's signed notices, each kept once, emitting `payments.checkout.completed`, `payments.checkout.expired` and `payments.refund.issued`; whole refunds, from the site or Stripe's dashboard, emitted once; Marketplace › Payments to VM Website's AdminPayments board, with Connect Stripe, the five steps, the notices' check and the money settings; the Dashboard's `payments.connect` step and `payments.notices` item; and the daily `payments.prune_events`.
- Review fixes before the release (Codex and CodeRabbit on #211): five notices, so a pending refund settles and a failed one is kept failed and shown on the Dashboard; notices heard in any order; a refund after a part refunded in Stripe refunds what's left; the currency held by a lock while a checkout starts; a notice's signature read by ASCII patterns, whole seconds compared; whole-number lines and rates; the page's dialogs kept open while their request is out, the version read again after a conflict before Save is offered again (or said when that read fails), and a save kept shown when the read after it fails.
