# mechframe CLI

Built in phase K5 (the contract: `dev plans/contracts/k5-cli-and-site-template.md`; decision 0047). The CLI is written in Python, using the standard library plus `jsonschema`. It copies from, and checks against, **the MechFrame checkout its own code sits in**, and fetches nothing, but for `mcp`, which keeps a checkout of its own. `upgrade` reads that checkout through Git, so it needs Git and a clone (decision 0053).

From the repo root:

```powershell
python -m pip install --require-hashes -r requirements.txt -r requirements-dev.txt -r requirements-mcp.txt   # the pinned, audited tools
python -m pip install --no-deps --no-build-isolation -e .   # once: the CLI as mechframe and mf, from this checkout; fetches nothing
mechframe check --site C:\path\to\site
```

Without installing it, `python -m mechframe` works with `cli` on the path: `$env:PYTHONPATH = "cli"`. Where TeX's Metafont `mf` comes first on the PATH, `mechframe` always works (decision 0034).

| Command | Does | Built |
| --- | --- | --- |
| `mechframe catalog [--check]` | Writes `catalog.json` from every built module's manifest. `--check` only says whether it's current | #91 |
| `mechframe check [--site <dir>] [--json]` | Validates the lock and the copied manifests. Lists edited, missing and added files in copied folders, copies behind this checkout, modules the site's kernel doesn't meet (decision 0102), and open advisories. Exits 2 on an invalid lock or manifest, 1 on such a module or an open high or critical advisory, 0 otherwise | #91, #250 |
| `mechframe new <dir> [--name <site name>] [--theme <name>] [--twin <name>]` | Makes a kernel-only site in an empty folder: copies `templates/site/` (without its build output) and this checkout's pinned requirements, writes the name and theme in, copies the theme's `tokens.css` and the kernel, and writes the lock. Refuses a folder that isn't empty, an unknown theme and a name that isn't one line, before writing anything; a failure half-way leaves nothing behind. Prints the next commands | #92 |
| `mechframe new <dir> --recipe <id>` | The recipe's modules too: checks the recipe first (built modules, their requirements, no conflicts), then `add` for each, after those it requires. The theme is the recipe's unless `--theme` is given; its settings are printed for Admin, Settings | #94 |
| `mechframe add <id> [--site <dir>]` | Brings in each module it requires that the site doesn't have, first (decision 0145). Checks the versions its `requires` names, conflicts either way and settings the site sets already, writing nothing on a refusal. Copies the module, rewrites both registries, adds its settings to `.env.example` and `.railway/railway.ts`, and records its hashes in the lock. Prints the settings to set, its migration and the site's tests | #94 |
| `mechframe remove <id> [--site <dir>]` | Refuses while another module requires it. Removes its code, registry and lock entries, and comments its settings out. Keeps its tables, its migrations and its `railway.ts` lines | #94 |
| `mechframe twin <theme> \| none [--site <dir>]` | Gives a site a second theme, dark for a light one or light for a dark one, so its visitors choose (decision 0148). Writes `web/src/theme/twin.css`, its import in `web/src/main.tsx`, both names on `web/index.html`'s `<html>` and the lock's `twin`, all or none; `none` takes them out. The twin's tokens come from the commit the site's kernel came from, so `upgrade` knows them. `new --twin` starts a site with both | decision 0148 |
| `mechframe new, add, remove, twin ... [--dry-run] [--json]` | `--dry-run` makes every check, says what the run would do and writes nothing. `--json` answers a program; a refusal is `{"refused": why}`, exit 2 | decision 0145 |
| `mechframe mcp [--folder <dir>] [--follow <branch>] [--checkout <dir>]` | The MCP server, below | decision 0145 |
| `mechframe create-owner <email> [--site <dir>]` | Runs the site's `python -m app.owner <email>` with its `.venv`: the address's account becomes the owner and a one-time link to set its password is printed. With an owner already, only an owner's own address gets a new link | #95 |
| `mechframe seed [--site <dir>]` | Runs the site's `python -m app.seed` with its `.venv`: every module's seed data, each after those it requires, then the site's own, in one transaction. A second run leaves the same rows; it records another `kernel.seed.ran` audit entry and stores the images again, the same bytes over whatever is at a seed key (`<id>/seed/`). Refused unless `MECHFRAME_ALLOW_SEED=1` is in the environment for the run, never on a live site (hook 4, decision 0052) | #102 |
| `mechframe upgrade kernel [--site <dir>] [--from <ref>] [--base <commit>] [--merged <path>]... [--dry-run]` | Takes the kernel's and the template's changes from a Git ref of this checkout, `main` by default (run `git fetch` first; it fetches nothing). Each file three ways: the base the lock records (`kernel.commit`, or found by the lock's hashes; `--base` names it), the site's, the new copy. A file the site left alone takes the new copy; one only the site changed stays; one of the template's that both changed in places apart gets both changes (decision 0133); where else both changed, nothing is written but a diff for each in `.mechframe/upgrade/`, and it exits 1 until each is merged and named with `--merged <path>`. Never compares `backend/app/site/`, `web/src/site/`, the registries, `.env.example` or `.railway/railway.ts`, but writes a file new in the template's site folders where the site has none, and names it; prints the template's new settings, the modules left behind when the Python pins are new, and the site's next steps. Exits 2 when refused | #111 (decision 0053) |
| `mechframe upgrade <id>... \| all` | The same for the modules named, or for the kernel, the template and every module at once, from one commit. The lock's hashes are a module's base. Refused, with nothing written, when the site would end up with a requirement not met, a conflict or a setting two of them set, or when it would go back to an older copy. A module's new settings go into `.env.example` and `.railway/railway.ts` and are printed. Needs a full clone, not a shallow one | decision 0129 |
| `mechframe upgrade ... --json` | The same run for a program: its versions, files, new settings and migrations, the entries of `updates.json` new to the site, and `held`, each reason the site's owner should see it first, empty when it can go live by itself. Without `--json`, the reasons are printed. Exits as `upgrade` does | decision 0130 |

## The MCP server

`python -m mechframe mcp` lets an AI tool build and keep a MechFrame site: SPEC 17, `dev plans/contracts/mcp-server.md`. It needs Python 3.12 or newer and Git, and no checkout: it downloads MechFrame and keeps it in the computer's cache folder (`%LOCALAPPDATA%\mechframe` on Windows, `~/Library/Caches/mechframe` on a Mac, `~/.cache/mechframe` on Linux).

Install it once, with the Python the AI tool will start:

```powershell
python -m pip install "mechframe[mcp] @ git+https://github.com/mechframe/mechframe"
```

Claude Code, in the folder the site is in or goes in:

```powershell
claude mcp add mechframe -- python -m mechframe mcp
```

Any other tool (Claude Desktop, Cursor, VS Code) takes the same thing as JSON, with the folder named, since it starts the server from a folder of its own. In VS Code, put it in `.mcp.json` in the folder you have open. Its older `.vscode/mcp.json` has `"servers"` where this has `"mcpServers"`:

```json
{
  "mcpServers": {
    "mechframe": {
      "command": "python",
      "args": ["-m", "mechframe", "mcp", "--folder", "C:\\path\\to\\the\\site"]
    }
  }
}
```

Then ask for a site. The server writes in that folder alone, says its plan before each change, and leaves a site with changes not committed as it is.

- `--follow <branch>` takes MechFrame from that branch, not `released` (or `main` while there's no `released`).
- `--checkout <dir>` uses a clone of your own as it is, its uncommitted changes too, and downloads nothing: for working on MechFrame itself.

The code: `server.py` (the tools and their words), `runs.py` (the folder, Git and plan rules, and the CLI run) and `download.py`.

The site's layout, the lock's hashes and the advisories' entries: SPEC.md sections 4 and 13. The template itself: `templates/README.md`. The code is in `cli/mechframe/`, and its tests are in `cli/tests/`.
