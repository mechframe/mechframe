# Changelog: site-watch

## 0.1.1

- Fixed: a file that had broken a page, and then turned the check away, counted as one that loads again, and an email said so. The page stays broken, and says which file, until two looks find it loads.
- Fixed: a registry that turned the question away took back the warning that a domain runs out. It's asked again in an hour instead.
- Fixed: a script or a page that moves to an odd port was called missing, or not on the public internet. Neither can be told from here, so that's what it says.
- Fixed: with more than 48 sites that all took the longest they may, the last ones were cut off each time.
- Fixed: an address with the other scheme's port, such as `http://shop.example:443`, was watched at another place than the one typed. It's refused, as any port is.
- Fixed: what's typed in "Change what's watched" while it saves was lost as it closed. The form holds still until the site answers.
- "Good until" names the day the emails name, whatever the browser's own time zone or the registry's.
- **To upgrade:** `mechframe upgrade all`, or copy the module's files again over the site's. No migration, and no route changes.

## 0.1.0

The first version (`dev plans/contracts/site-watch.md`, decision 0165).

- A site's home page and up to 19 more opened every five minutes, as a visitor would, with each page's own scripts and styles; its forms and its checkout tried each hour with nothing kept, on a MechFrame site; when its certificate and its domain run out.
- Twice, a minute apart, before a page, its files or a form is called broken, and nothing is said of a site when it's this one's own connection that's down.
- An email when something breaks, with what puts it right, and one when it works again: one for each look, six a day for one site at most.
- `/admin/watch`: every site and how it stands, and each one opened: what's wrong, everything that's looked at, how much of the time it was up, and what broke in the last 90 days.
- It requires the kernel `^0.1.0-dev.37`.
