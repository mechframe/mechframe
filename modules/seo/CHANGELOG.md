# Changelog: seo

## 0.1.0

The first version (`dev plans/contracts/seo.md`, decision 0149).

- Every page the sitemap lists, as a visitor gets it, with what it lacks: it doesn't open, no title, description, heading, words or picture, the same title or description as another page, hidden, pictures with no words, or a title or description that's long.
- `/admin/seo`: how many pages are ready, what the whole site says of itself, and each page as Google and a shared link show it, with why each fault matters and a way to its editor.
- A share picture for a page with none, from its title and in the site's own colours: by hand, or for every page with one switch, off to start with.
- The dashboard says when a listed page doesn't open, and when pages have no title or description.
- It requires the kernel `^0.1.0-dev.19`, which lets a module read the site.
