# Changelog: docs

## 0.1.0

- The first build (`dev plans/contracts/docs.md`, decision 0146):
  - a site's guides are Markdown files kept with its code, one folder deep, given with their menu through `Docs` (hook 12) and checked as the site starts, every fault with its file and line;
  - `/docs`, `/docs/:page` and `/docs/:folder/:page`, with a side menu, search, code to copy, tabs, notes, what's on the page, the next guide and "Suggest a change to this page";
  - old addresses go on to new ones (`moved`);
  - each guide in site search, the sitemap, `llms.txt` and the server copy, with a `TechArticle`;
  - `public.ts`'s `useDocsMenu`, `useGuide`, `useGuideSearch`, `GuideParts` and `CodeBlock`, for a site's own pages.
- It requires the kernel `^0.1.0-dev.16`, which leaves `/docs` to the site while `DEBUG` is on.
