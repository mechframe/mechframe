---
feature: The docs module, a site's guides: Markdown files kept with the site's code, drawn at /docs with a side menu, search, code to copy and what's on this page
status: approved to build; its merge is the owner's to give
approved: 2026-12-30, the owner, by card ("The docs module", what gets built first for MechFrame's public site), on the look approved the same day; the calls in §7 are this contract's own
plan: `docs/plans/module-roadmap.md`, wave 4, brought forward for MechFrame's public site
pr: one, its number read from GitHub after the push; decision 0146; SPEC 1.11; migration `docs_0001`; the kernel's next build
---

# Contract: `docs`

## 1. Goal

A product's site explains the product. Its guides are written beside the code they describe, reviewed as code is, and always say what the version on the site does. Someone who arrives from a search finds the page, copies the command, and sees where they are among the rest. An AI that runs no scripts reads the same words.

**Next to the modules already here:**
- `pages` holds what an owner types and changes in the admin, one segment deep. A guide is a file, in Git, and may sit in a folder.
- `blog` is dated; a guide is true until it's changed.
- The roadmap's `wiki` is written by a site's people, `helpdesk` answers them, `changelog` says what's new: all stay modules of their own.

## 2. Interfaces

### A guide

A Markdown file in the folder the site's code names. `install.md` answers `/docs/install`, `modules/blog.md` answers `/docs/modules/blog`, and an `index.md` its folder's own address. One folder deep, no more. A name is lowercase letters, digits and single hyphens. `README.md` and a file starting with `_` aren't guides.

It opens with lines between two `---`:

| Line | What it is |
|---|---|
| `title` | the page's heading, required |
| `summary` | the line under it, the words search engines show, and the menu's `llms.txt` line; required |
| `menu` | a shorter name for the menu |
| `badge`, `tone`, `detail` | a small label beside the title ("Stable"), its color (`neutral`, `success`, `warning`, `danger` or `info`), and quiet words after it ("Version 0.1.14") |
| `wide: yes` | no "On this page", and the room it took |
| `edit: no` | no "Suggest a change to this page" |

Under them, Markdown as the kernel draws it (`kernel.markdown`), with these on top:

- **`##` and `###`** are the page's places: each has an address (`/docs/install#what-you-need`), its own with `## Heading {#need}`, and each `##` is a line in "On this page", without the `1.` it may start with.
- **A fenced block** is code with a Copy button.
- **A picture** is a line of its own, with its size, so the page doesn't jump: `![What it shows](/pictures/editor.png "The words under it.") 1200x785`. It's a file of the site's web app (`web/public/`).
- **A block between `:::` lines** is one of five:

| Block | Draws |
|---|---|
| `::: say` | what to tell an AI, or type to someone, as a message |
| `::: note` or `::: careful` | an aside, or a warning |
| `::: tabs Your AI tool` | one of several, chosen by its name; each part starts with `== Its name` |
| `::: choose` | two lists side by side, the first for and the second against, each with its `== Heading` |
| `::: rows` | named rows, `== For visitors`, then the words |

**A link** to another guide is written as the file it is (`[Pages](pages.md)`, `[Install](../install.md#need)`), so it works on GitHub too, and drawn as its address.

### What the site's code gives it (hook 12)

```python
"docs": Docs(
    folder=Path(__file__).parent / "guides",
    menu=(
        Section("Start here", ("install", "first-site")),
        Section("Modules", (Folder("modules"), "every-site")),
    ),
    edit="https://github.com/acme/site/edit/main/backend/app/site/guides/{file}",
    moved={"setup": "install"},
)
```

- `Folder("modules")` is one line in the menu, `modules/index.md`, and its guides show under it while the reader is on one of them: in the order given (`Folder("modules", ("blog", "pages"))`), or by name.
- `edit` is where "Suggest a change to this page" goes; without it the line isn't there.
- `moved` sends an old address to the new one (a 301). `/docs` with no `index.md` is a 302 to the first guide in the menu, which may be another one tomorrow.

**The files are read and checked once, as the value is made,** so a site with a broken guide fails its tests and never its visitors. Every fault is told at once, each with its file and line: a guide that isn't in the menu or is twice, one the menu names that isn't there, a link to a guide or a place that isn't, a missing title, a picture with no size or no words for someone who can't see it, a block left open or misspelled, two places with one address, an old address a guide still answers.

Without options the module has no guides: `/docs` is a 404 and nothing shows in the menu.

### HTTP (`/api/docs`), both public

- `GET /menu` → `{sections: [{title, pages: [{title, path, pages: [{title, path}]}]}]}`, empty with no guides.
- `GET /page?path=/docs/install` → the guide: `{path, title, summary, badge, tone, detail, wide, contents: [{id, title}], parts, next: {title, path} | null, edit: string | null}`, or 404 `docs.page_not_found`. Its `path` isn't the one asked for when that one has moved, or is `/docs` with no `index.md`: the first guide in the menu.
- `parts` is a list of typed parts (`words`, `heading`, `code`, `picture`, `say`, `note`, `tabs`, `choose`, `rows`). Only `words`, and a row's or a list's, is HTML, made and cleaned by the kernel.

### Pages

`/docs`, `/docs/:page` and `/docs/:folder/:page`, in the site's frame, to the approved drawings: the search box and the menu on the left (behind "All docs pages" on a phone), the guide, and "On this page" on the right of a wide window. The next guide in its section, and "Suggest a change to this page", under it. A folder's guides have no next, as on the drawings: they're looked up, not read through, and the folder's own page goes on past them.

**Search** finds a guide by its name at once, from the menu already in the page, and by its words through `GET /api/kernel/search?type=docs.page`, 50 at once. It says when there are more, and when the site didn't answer.

**Server copy** (SPEC 9): each guide's words in the same order, every tab's included, with a `TechArticle` JSON-LD; the sitemap and `llms.txt` list them all.

**The header's menu:** Docs, while there's a guide (`links`, decision 0056).

**Hooks:** site options, search, server copy. No admin page, permission, setting, event, host variable or seed, and nothing about a person.

### The kernel

With DEBUG on, FastAPI's own API pages answer `/docs`, `/redoc` and `/openapi.json`, ahead of every module. They move under `/api/kernel`: `/api/kernel/docs` and `/api/kernel/openapi.json`; `/redoc`, which said the same, goes. A live site never served them.

## 3. Data

Branch `docs`, migration `docs_0001`: one table, `docs_page` (`id`, `address` unique, `digest`, `changed_at`), which holds no words. The job `docs.sync`, every five minutes, compares it with the guides the site has: one that's new or changed is put in site search and dated, one that's gone is taken out. A worker's first run indexes every guide, so a site that took docs off and put it back has them all in search again. So search is at most five minutes behind a deploy, and the sitemap says when each guide last changed.

## 4. Files

`modules/docs/` whole, `kernel/backend/kernel/app.py`, decision 0146, SPEC 1.11, guides for the harness (`harness/guides/`) and the generated files.

## 5. Out of scope

- Writing guides in the admin; versions of the docs side by side; translations; code in colors; comments and "was this helpful".
- MechFrame's own guides, a page for each module made from its `module.json`, and its public site's header, home page and dark theme: the site's own work, on this.

## 6. Limits to know

- A link's address given apart from it (`[words][ref]`) and footnotes aren't read: each piece of a guide is drawn alone. They're refused, by line.
- The start can't see the web app's files, so a picture that isn't there shows its words instead.

## 7. Calls made here

1. **Files, not an editor.** The approved drawings say "Suggest a change to this page", which is a file in a repo. An owner who types in the admin has `pages`.
2. **`/docs` is fixed.** A site that calls it Help can't yet.
3. **A broken guide stops the site's start**, which its tests see first. A page that quietly links nowhere is worse, since nobody hears of it.
