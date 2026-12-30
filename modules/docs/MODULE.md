# docs

A site's guides at `/docs`: Markdown files kept with the site's code, with a side menu, search, code to copy and what's on each page. The contract is `dev plans/contracts/docs.md`; decision 0146 records the module.

## What it does

A guide is a Markdown file in the site's own repo. `install.md` answers `/docs/install`, `modules/blog.md` answers `/docs/modules/blog`, and an `index.md` its folder's own address. It's written, reviewed and put live as code is, so the guides always say what the version on the site does.

Each guide shows the search box and the menu on its left (behind "All docs pages" on a phone), its words, and "On this page" on its right. Under it are the next guide in its section (none in a folder, whose guides are looked up rather than read through) and "Suggest a change to this page". Code has a Copy button. A guide may also hold a message to say to an AI, notes and warnings, a choice of tabs, two lists for and against, named rows and pictures.

**The site is told about a broken guide, never its visitors.** Every file is read and checked as the site starts, and as its tests do: a link to a guide or a place that isn't there, a guide the menu forgot, a picture with no words for someone who can't see it. Every fault comes at once, each with its file and line.

Someone, or an AI, that runs no scripts reads the same words, every tab's included.

## Use when / avoid when

- Use when: a product, a tool or a service needs instructions people look things up in, in more than a page or two.
- Use when: the guides are written beside the code they describe, and anyone may suggest a change to one.
- Use when: people and their AI tools copy commands and settings out of the pages.
- Avoid when: the owner writes and changes the pages in the admin; use `pages`.
- Avoid when: the words are news, each with a date; use `blog`.
- Avoid when: it's one page of answers, such as an FAQ; use `pages`.

## What it adds

- **Routes**, under `/api/docs`, both public: `GET /menu` (the side menu, empty while there are no guides) and `GET /page?path=/docs/install` (the guide, as typed parts; 404 `docs.page_not_found`). An address that moved answers the guide it moved to, whose own `path` says where.
- **Public pages:** `/docs`, `/docs/:page` and `/docs/:folder/:page`, and Docs in the site's header while there's a guide. A site that wants its own look draws the same addresses in its own code, and the site's win. The server copy answers each with a `TechArticle`; an address that moved is a 301; the sitemap and `llms.txt` list every guide.
- **Admin pages, permissions, settings, events, notifications, seed:** none.
- **Table:** `docs_page` (migration `docs_0001`, branch `docs`): each guide's address, a mark that changes when its file does, and when that was. No words, and nothing about a person.
- **Job:** `docs.sync`, every five minutes: site search and the sitemap's dates as the guides are now.
- **Hooks:** the site's options (12), search (3: `docs.page`, by title and words) and the server copy.

## Settings and env vars

None. The site's code gives the guides, in its `app/site/options.py` (hook 12):

```python
from pathlib import Path

from docs.public import Docs, Folder, Section

OPTIONS = {
    "docs": Docs(
        folder=Path(__file__).parent / "guides",
        menu=(
            Section("Start here", ("install", "first-site")),
            Section("Modules", (Folder("modules"), "every-site")),
        ),
        edit="https://github.com/acme/site/edit/main/backend/app/site/guides/{file}",
        moved={"setup": "install"},
    )
}
```

- `Folder("modules")` is one line of the menu, `modules/index.md`, and its guides show under it while the reader is on one of them: by name, or in the order given (`Folder("modules", ("blog", "pages"))`).
- `edit` is where "Suggest a change to this page" goes. Left out, the line isn't there.
- `moved` sends an old address on to the new one.

Left out, the site has no guides: `/docs` is a 404, and nothing shows in the header.

## Install notes

`mechframe add docs`, then the migrations, then a folder of guides and the option above. A site whose worker runs apart from its web app gives both the same options, as the template does.

A guide opens with its facts, then Markdown as every other body on the site is written:

````markdown
---
title: Install Kettle
summary: The line under the title, which search engines show too.
menu: Install
---

## What you need {#need}

- Python 3.12 or newer, and [a kettle](parts/whistle.md)

## 1. Install it

```bash
python -m pip install kettle
```

::: tabs Your computer
== Windows
Run `kettle add --port COM3`.
== Mac or Linux
Run `kettle add --port /dev/ttyUSB0`.
:::

![The kettle's settings](/pictures/settings.png "The words under it.") 1200x785
````

| Line at the top | What it is |
| --- | --- |
| `title`, `summary` | the heading, and the line under it; both required |
| `menu` | a shorter name for the menu |
| `badge`, `tone`, `detail` | a label beside the title ("Stable"), its color (`neutral`, `success`, `warning`, `danger` or `info`), and quiet words after it |
| `wide: yes` | no "On this page", and the room it took |
| `edit: no` | no "Suggest a change to this page" |

| Block | What it draws |
| --- | --- |
| `::: say` | what to tell an AI, or type to someone, as a message |
| `::: note`, `::: careful` | an aside, or a warning |
| `::: tabs Your computer` | one of several, each under `== Its name` |
| `::: choose` | two lists side by side, the first for and the second against, each under its `== Heading` |
| `::: rows` | named rows, each `== Its name` and then its words |

- A link to another guide names its file (`[Whistle](parts/whistle.md#fit-it)`), so it works on GitHub too.
- A picture is a line of its own with its size after it, and a file of the site's web app (`web/public/`).
- `README.md`, and a file or folder starting with `_`, isn't a guide.
- A comment that starts its line (`<!--` to `-->`, over as many lines as it takes) hides all it holds.
- `harness/guides/` in MechFrame's repo has one of everything.

## Extension points

- **Web, `@/modules/docs/public`:** `useDocsMenu()`, `useGuide(path)` and `useGuideSearch(words, sections)`, `GuideParts` (a guide's body, for a page of the site's own look), `CodeBlock` (code with a Copy button, for any page: `<CodeBlock code="kettle boil" what="Copy the command" />`), `DOCS`, and the types `DocsMenu`, `Guide`, `GuideLink` and `GuidePart`.
- **Backend, `docs.public`:** `Docs`, `Section` and `Folder`, and `Guide`, what the page route answers.
- **Its colors** follow the theme. A site may set its code blocks' own: `--mf-docs-ink`, `--mf-docs-ink-words`, `--mf-docs-ink-edge`, `--mf-docs-button` and `--mf-docs-button-edge`. A site with a sticky header sets `--mf-docs-top` to its height, so the menu and a place someone jumps to clear it.

## Known limits

- One folder deep, in one language, and always the newest version: no versions side by side.
- `/docs` is fixed. A site can't call it Help yet.
- Search finds whole words of three letters or more, and is up to five minutes behind a deploy. A guide's name in the menu is found at once. It lists 50 guides at most, and says so.
- Code has one color, whatever its language.
- A link whose address is given apart from it (`[words][ref]`), and a footnote, are refused by line: each piece of a guide is drawn alone.
- The start can't see the web app's files, so a picture that isn't there shows its words instead.
- In a repo with a folder named `docs` at its root, `ruff` may sort `from docs...` with the site's own imports.

## Source and license

New code for MechFrame, proprietary (decision 0008).
