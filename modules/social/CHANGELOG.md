# Changelog

## 0.1.4

- Added: what becomes of its people in a test copy of the site (`privacy.py`'s `MADE_UP`, hook 21, decision 0168): what was shared stays, and who shared it is made up. Nothing is posted to Buffer or taken back from a test copy (409 `social.test_copy`).
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.39` or later, so upgrade the kernel first.

## 0.1.3

- Changed: when a post goes out is picked with the kit's `DatePicker` (decision 0158): Tomorrow at 9 AM, Friday, Monday, or a day and time of its own, then the whole of it in words, the weekday and the time zone with it. A time that's gone by, or one the clocks skip, is refused in the page.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.31` or later, so upgrade the kernel first.

## 0.1.2 (2026-12-14)

- Changed: every date is in US order, "November 24, 2026 at 09:00 AM", whatever order the reader's browser writes dates in (decision 0107; the owner's pick), and so is the day in "This already went to @you on November 24".

## 0.1.1 (2026-12-06)

- Fixed (the v1.0 gate's evidence, `dev plans/2026-12-06-v1-gate-evidence.md`): `MODULE.md` heads every section SPEC 17 asks of it, now checked by `tools.validate_schemas`. Settings and env vars, Install notes, Extension points and Known limits say what What it adds and Use when said, with the install steps; From is now Source and license.

## 0.1.0 (2026-11-24)

- Social posting (`dev plans/contracts/social.md`, decision 0067): a published post shared to the site's channels through Buffer from its editor's Share card, to Buffer's queue, now, at a set time or as a draft in Buffer; each channel's share stored before it's sent, so one with no answer counts as shared; Refresh and Take it back; the Buffer token on the host (`BUFFER_ACCESS_TOKEN`) or saved in Settings, the saved one winning, with Check the token; the Dashboard's item for a share that failed or wasn't confirmed, and the setup step Connect Buffer.
- The kernel's `server_copy.preview`, `search.public_document`, the `content.share` slot and `ShareParts` for it (decision 0067).
