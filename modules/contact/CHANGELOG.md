# Changelog: contact

## 0.1.8

- Added: what becomes of its people in a test copy of the site (`privacy.py`'s `MADE_UP`, hook 21, decision 0168): names, addresses and messages are made up; topics stay.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.39` or later, so upgrade the kernel first.

## 0.1.7

- Added: the form can be tried with nothing kept (`rehearsals.py`, hook 18, decision 0165), so `site-watch` on another site can say when it stops working. No message is kept, and nobody is told.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.37` or later, so upgrade the kernel first.

## 0.1.6

- Fixed: in an open message, the comma stays with the address before it. On a phone the line under the name began with a comma, and on a computer there was a gap before it. A long address breaks inside the card.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: seen failing first, in a browser at 1440, 390 and 320px.

## 0.1.5

- Changed: "Delete this message?" has its buttons as the other modules' dialogs do: at the right, Keep it first, then Delete it. They were at the left, the other way round.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: seen failing first.

## 0.1.4

- Fixed: when someone else saved the contact form's settings first, Settings says to choose which values to keep and draws the choice, as every other section does. It said so and drew nothing, so the only way on was to reload.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: each seen failing first.

## 0.1.3

- Added: its notice to staff carries a name for staff, shown by a site's Email log: New contact message, for staff (decision 0128). No email's own words change. It requires the kernel `^0.1.0-dev.14`: run `mechframe upgrade kernel` first. No migration.

## 0.1.2

- The Settings section ("Contact form" on Settings › Site) is drawn to the Site tab's board (VM Website Dev 17's T1 and T2; decision 0040, amended).
- The "Add a topic" button is as wide as its words. It used to stretch across the card.
- Each topic's "First" switch is labelled like a field's label: the theme's meta size, muted, at weight 400. It has no rule above it, as a row of switches has.
- A topic's name, its "First" switch and its Up, Down and Remove buttons share one line while they fit.
- The section's parts (the intro and the topics) are 18px apart; the topics are 12px apart.

## 0.1.1

- Its reads and its send in `public.ts`, for a site that draws its own form: `useContactForm`, `useSendMessage`, `fieldErrors` and the types `ContactFormAnswer`, `NewMessage`, `Received`, `Topic`, `FieldErrors` and `MessageField` (MODULE.md, "Extension points"). `ContactForm` works through the same hooks.
- "Message sent" takes focus once it's drawn, not in a frame asked for on success, which a loaded machine could run first.

## 0.1.0

- First version: the contact form at `/contact` and `ContactForm` for a site's own page, held messages set apart as spam, a notice to the Inbox's readers (decision 0059), a newsletter sign-up for `campaigns`, the Inbox with its tabs, actions and export, the Settings section, the daily prune, the server copy, and the bot check, privacy, seed and dashboard hooks (`dev plans/contracts/contact.md`, approved 2026-11-22).
