# Changelog: redirects

## 0.1.0

The first version (`dev plans/contracts/redirects.md`, decision 0154).

- Old addresses sent to where their pages are now: exact ones, or everything under one, with the rest of the address kept. A page of the site's always wins.
- `/admin/redirects`: one added at a time or a pasted list read back first, how often each is used, and what's wrong with it. None that goes round in a circle can be saved.
- The addresses people and search engines ask for that lead nowhere, counted without who asked, each with a way to send it on.
- The dashboard says when one is asked for five times in a week. No email.
- It requires the kernel `^0.1.0-dev.33`, which holds hook 17.
