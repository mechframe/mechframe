# Changelog: snag-list

## 0.1.0

The first version (`dev plans/contracts/snag-list.md`, decision 0160).

- A flag on the site's own pages, for staff alone. **Point at it** picks what's pressed, by mouse, finger or keys, and the page never hears the press. What's wrong is said in words, or of the whole page.
- Each open one numbered at its spot on the page. **Mark fixed**, then **It's good** or **Still wrong** once somebody has looked.
- `/admin/snags`: to fix, to check and done, each opened where it is, and in a window as wide as it was seen.
- What's to fix as text, page by page, for a person or an AI agent.
- It requires the kernel `^0.1.0-dev.34`, which has the slot `site.tools`.
