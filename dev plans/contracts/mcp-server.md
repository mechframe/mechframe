---
feature: An MCP server, so someone building with an AI tool can use MechFrame by asking for a site
status: approved, built in one part, merged on the owner's yes
approved: 2026-12-30 (the owner, on cards: "MCP server first, app later", then "Build it now, for our own sites")
plan: SPEC 12 and 17, which had it as "Later"
pr: read from GitHub just before each push
---

# Contract: the MCP server

## 1. Goal

Someone with an AI tool (Claude Code, Claude Desktop, Cursor, VS Code or another that speaks MCP) adds one server and asks for a site. Their AI picks the modules, makes the site in their folder, adds to it later and keeps it up to date. The code is theirs from the first minute. They need no checkout of MechFrame and no manual.

First for the owner's own sites. Nothing is published before the owner says so.

## 2. What they do once

1. Have Python 3.12 or newer, and Git.
2. Install it and add it to their AI tool (`cli/README.md`, "The MCP server").
3. Open the folder the site goes in, and ask.

## 3. The tools

| Tool | Does | Writes |
| --- | --- | --- |
| `how_to_start` | The picking guide, every module with when to use it and when not, the recipes, the themes | no |
| `read_guide` | One module's whole guide; or `settings`, every variable; or `themes` | no |
| `check_site` | The site's modules and versions, what's behind, what was edited, open advisories | no |
| `new_site` | A new site: the kernel, a site around it, a recipe's modules | yes |
| `add_module` | A module, and any it needs | yes |
| `remove_module` | Takes a module's code out; its data stays | yes |
| `offer_light_and_dark` | A second theme, so visitors choose light or dark; `none` takes it out (decision 0148) | yes |
| `update_site` | Everything up to MechFrame's newest, or the modules named; the site's own work kept | yes |

There's no tool that recommends modules. The person's AI reads the brief and picks from the guide.

## 4. The promises

- **The plan first.** A tool that writes answers first with what it would do and a code, and has written nothing. Called again with the code, it does exactly that, or refuses if the site or MechFrame changed since.
- **One folder.** It writes only inside the folder it was started for.
- **Nothing lost.** It won't touch a site that isn't in Git or has changes not committed.
- **Files only.** It never runs the site, opens a database, deploys, makes an owner's account or asks for a password or a key. It says which commands to run.
- **Quiet.** It runs on the person's computer, talks to GitHub alone and sends nothing about them.
- **One day's MechFrame.** The code that copies and the files copied are of one commit, named in each answer.

## 5. Where MechFrame comes from

The server downloads it from GitHub into the computer's cache folder, and asks for a newer one at most once an hour. It takes the branch `released`, what MechFrame's test site ran well for a day (decision 0132), or `main` while there's no such branch. With no internet it works from the last one and says so. Files no one used for a month are taken away.

## 6. Not in it

- A hosted server, an account, a price, a package on PyPI or npm, an entry in the MCP Registry, a change to the license: each is its own yes.
- Making the owner's account, seed data, deploys and backups.
- Merging a file both sides changed: it writes the differences, and the person's AI does it.
- Themes and modules made by others.

## 7. Proven by

- `cli/tests/test_server.py`: each tool through the protocol, each promise broken on purpose; `test_download.py`: no internet, a download cut off, a branch rewritten. On Windows, macOS and Linux.
- A fresh AI with this server and a three-line brief, and nothing else: it builds a site, adds a module, passes the site's own tests and takes an update. What it stumbled on is in the pull request.
