# AGENT-GUIDE: building a site with MechFrame

You are an AI agent asked to build a website with MechFrame. This page is your front door. With a checkout, `SPEC.md` section 17 holds the same flow, and wins where they differ.

**Two ways in, one flow:**

- **Through the MCP server** (`python -m mechframe mcp`, decision 0145): you have its eight tools and no checkout. This page, the modules, the recipes and the themes are what `how_to_start` answers.
- **From a checkout of MechFrame:** you read the files and run the CLI, `python -m mechframe <command>` (`cli/README.md`).

| To | MCP tool | CLI |
| --- | --- | --- |
| Pick modules | `how_to_start` | `catalog.json`, `recipes/` |
| Read one module's guide | `read_guide(name)` | `modules/<id>/MODULE.md` |
| Read what each variable is | `read_guide("settings")` | `docs/HOST-VARIABLES.md` |
| Start a site | `new_site` | `mechframe new <dir> --recipe <recipe>` |
| Add a module, with any it needs | `add_module` | `mechframe add <id>` |
| Take one out, its data kept | `remove_module` | `mechframe remove <id>` |
| Offer light and dark, or go back to one | `offer_light_and_dark` | `mechframe twin <theme>`, `mechframe twin none` |
| Check a site | `check_site` | `mechframe check` |
| Bring a site up to date | `update_site` | `mechframe upgrade all --from <commit>` |

The five tools that write answer with a plan first and write only when called again with its code. On the CLI, `--dry-run` says the plan.

## Rules

- Pick from the modules' `use_when` and `avoid_when` and the recipes' `fits`. Read a module's guide only for finalists. Never read module source code to decide.
- Ask at most 3 questions, and only ones whose answer changes the module list.
- Nothing is copied into the site until the owner confirms the module list.
- Keep the site in Git from its first day, and commit after each module, so every change can be taken back.
- Never ask for a password or a key in the chat. The owner types those into the site's `.env` or their host.
- Report the exact commands you ran and their results. Never claim tests pass unless they ran.

## The flow

1. **Read the brief.** Fill the brief card: purpose, visitors, content, accounts, money, interaction, integrations, sensitive areas, launch vs later. If the site replaces an existing one, read that site; its pages are requirements too.
2. **Ask, if needed** (at most 3): do visitors get accounts? does money change hands, and for what? do visitors talk to each other or under content?
3. **Match a recipe** whose `fits` lines describe the site. If none is close, or it names a module that isn't built yet, start from `minimal` and add the others.
4. **Pick modules.** Test each catalog entry's `use_when` and `avoid_when` against the card. Add every `requires`, check `conflicts`, prefer fewer modules, and mark each `launch` or `later`.
5. **Name the gaps:** needs no module covers. Each is either site code (in `site/` folders) or a module candidate.
6. **Present the plan** and wait for a yes:

   | Module | Why (from the brief) | Phase | Status |
   | --- | --- | --- | --- |

   Then list the modules considered and dropped (with the `avoid_when` reason), the gaps, and the settings to decide.
7. **Build:** start the site with its recipe, put it in Git, then add or remove a module for each change to the recipe. Run the commands each step answers with, in the site's folder. Where the owner wants visitors to choose light or dark, start it with a second theme too (`twin`), or give it one later. Set the theme, each module's settings and the env vars it names. Write the brief card (one line for each of its headings) and the confirmed list into the site's `CLAUDE.md` and `AGENTS.md`, and build the site's own pages in its `site/` folders, as those files say.
   - **Whose words go where:** what the owner will change themselves is content, typed in the admin once the site runs: pages such as About or Visiting (`pages`), posts, photos. Code only the home page and what no module draws. Give the owner the list of pages to write, each with its address, and draft the words for them if they like.
8. **Check:** check the site and run its tests. Report what ran and what it returned.

## Picking: distinctions agents get wrong

| If the brief says | Pick | Not |
| --- | --- | --- |
| Media hosted on YouTube, SoundCloud, Spotify, Bandcamp | `embeds` | `audio-player` |
| Selling or previewing the site's own audio files | `audio-player` | `embeds` |
| Discussion under posts or items | `comments` | `community` |
| Real-time chat, channels, a Discord-like space | `community` | `comments` |
| Selling usage rights to files (beats, samples, compositions) | `licensing`, which brings `payments` | `shop` alone |
| Customers designing their own printed products | nothing yet: name it as a gap | `shop` alone |
| Any money at all | `payments` | |
| A buyer's bank takes a payment back: what it wants, by when, and the proof | `chargebacks`, with `payments` | |
| Checking the site page by page: staff press what's wrong and say why, and a person or an agent works through the list | `snag-list` | |
| Files for whoever has a printed code: on a CD, a shirt's tag, a card at a show | `download-codes`, with `downloads` | `shop`, which is for selling on the site |
| Old links that still land: a site that replaces an older one, or pages that moved | `redirects`; a changed domain name, `OLD_SITE_HOSTS` | |
| People following the site in a feed reader (RSS), or a site that had `/feed` on WordPress | `feeds` | `campaigns`, which is email |
| When a place is open, on holidays too, and "open now" | `hours` | `booking`, which is for appointments |
| Visual work by discipline | `portfolio` | `blog` |
| Many photos from one event or job, uploaded at once and looked through full screen | `galleries` | `portfolio` |
| Asking customers for a Google review once the work is done | `review-requests` | `campaigns` |
| A page for each video the site puts out on YouTube | `episodes` | `featured` |
| Instructions people look things up in, kept as files beside the code: docs, a manual, a help section | `docs` | `pages` |
| What's in one serving of a dish or product, in the US label's format | `nutrition-facts` | |
| Pick a base or a swap, and the picture, words and allergen line change with it | `swap-picker` | |
| A profile per member or artist | `roster` | `pages` |
| The dishes a site makes, with their allergens and versions, the recipe kept secret | `dishes` | `portfolio` |
| How every page looks on Google and when it's shared, and what's missing | `seo` | |
| Links that go nowhere, pictures that won't load, videos and songs that stopped playing | `link-check` | |
| Hearing that a site broke before a customer says so: its pages, forms and checkout, its certificate and domain | `site-watch`, on another site than the one it watches | |
| What breaks in visitors' browsers: on which page, in which browser, and the line of code | `error-desk` | |
| A private copy of the live site to try an update on, its people made up and its mail and payments off | `test-copy` (requires `backups`) | |

Accounts are a cost: add member sign-up only when a picked module needs it.
