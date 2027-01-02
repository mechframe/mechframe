# Changelog: chargebacks

## 0.1.2

- Added: what becomes of its people in a test copy of the site (`privacy.py`'s `MADE_UP`, hook 21, decision 0168): the words to a bank and the buyer's address are made up; what was bought stays.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.39` or later, so upgrade the kernel first.

## 0.1.1

- Fixed: with no chargebacks, the page's note stands in a card, in the kit's dashed box. It stood bare at the left of the page.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: seen failing first.

## 0.1.0

The first version (`dev plans/contracts/chargebacks.md`, decision 0153).

- Marketplace › Chargebacks: every payment a buyer's bank asks about or took back, the ones to answer first, by when, and what each is about in plain words.
- The proof the site holds of the sale, from every module that knows a part of it, shown as it will be sent, with the owner's own words.
- Put this in Stripe, as a draft and never sent from here; Copy it all; Open it again.
- Told when a bank asks, three days before it stops waiting, and when it decides, in the admin and by email.
- It says when Stripe doesn't tell the site about chargebacks, and what to add there.
- It requires the kernel `^0.1.0-dev.32`, which holds hook 16, `kernel.proof`, and payments `^0.1.12`, which hears the bank.
