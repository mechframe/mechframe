# Changelog: download-codes

## 0.1.1

- Added: what becomes of its people in a test copy of the site (`privacy.py`'s `MADE_UP`, hook 21, decision 0168): batches stay, and no code comes along: one opens the live site's files.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.39` or later, so upgrade the kernel first.

## 0.1.0

The first version (`dev plans/contracts/download-codes.md`, decision 0163).

- `/code`: a code typed, or in the box already from its QR code, opens its files, a few downloads each. No account and no email address.
- `/admin/download-codes`: a different code on each, up to 5,000 at once, or one for everyone; cards to print at home, ten to a page; the list for a print shop; a QR code that prints at any size; one code looked up, and more downloads allowed; stopped, and started again.
- `useCode` for a site's own page.
- It requires the kernel `^0.1.0-dev.33` and downloads `^0.1.16`.
