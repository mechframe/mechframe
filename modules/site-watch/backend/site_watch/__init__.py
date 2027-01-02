"""site-watch: a site used as a visitor would use it, and its owner told when something
on it breaks (`dev plans/contracts/site-watch.md`, decision 0165).

It opens the site's pages every five minutes through the kernel's guard
(`kernel.outside`), and every hour tries its forms and its checkout with nothing kept
(`kernel.rehearsal`, hook 18, on the site it watches, when that's a MechFrame one). It
runs on another site than the one it watches, since a site that's down can't say so.

`asking` and `registry` ask, `verdict` decides what's believed, `words` says it, and
`service` keeps it and tells people.
"""
