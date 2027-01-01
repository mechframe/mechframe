# Changelog: link-check

## 0.1.2

- Changed: whether another site's certificate would stop a browser is worked out by the kernel (`outside.certificate_fault`, decision 0165). What it says of a link is the same.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.37` or later, so upgrade the kernel first.

## 0.1.1

- A link to an old address that was sent on to another site (`redirects`, decision 0154) isn't called broken.
- A link whose page moved to an address that only looks the same once it's decoded is followed to it.
- It requires the kernel `^0.1.0-dev.33`, which says when a move leaves the site.

## 0.1.0

The first version (`dev plans/contracts/link-check.md`, decision 0150).

- Every link, picture and share picture on the pages the sitemap lists, checked: this site's own inside the site, other sites' through the kernel's guard, and players through YouTube's, Vimeo's, SoundCloud's and Spotify's own answer.
- `/admin/links`: the ones that go nowhere first, why, what puts each right, the pages it's on and a way to their editors, Check again, and It's fine as it is.
- What can't be told from here (a site that turns checkers away, or has a bad day) is said to be that, never broken.
- The dashboard says when links go nowhere. No email.
- It requires the kernel `^0.1.0-dev.20`, which holds the guard, `kernel.outside`.
