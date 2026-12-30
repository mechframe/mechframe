# 0145: `mechframe mcp`, a server on a developer's own computer, over the CLI and a download of its own

- **Date:** 2026-12-30
- **Status:** Decided; applied with its PR. The owner chose the direction ("MCP server first, app later", then "we decided to just make this an MCP server") and the design ("Build it now, for our own sites") on 2026-12-30. Amends 0047 (`add` and `new` fetch nothing) and 0050 (`add` stops on a missing module).
- **Context:**
  - SPEC 17 had an MCP server as "later". People who build with an AI tool should be able to use MechFrame by asking for a site, with no checkout and no manual.
  - The CLI already does the work, and its rules are tested: `new`, `add`, `remove`, `check`, `upgrade`. But it copies only from the checkout it sits in, only `upgrade` could say its plan first, and its words were for PowerShell alone.
  - An AI acts fast and on a guess. The person has to see a change before it happens and be able to take it back after.
- **Decision:**
  1. **It runs on the person's own computer, over stdin and stdout,** and writes files there. No server of ours, no account, no tracking.
  2. **Seven tools** (`dev plans/contracts/mcp-server.md`). No `recommend(brief)`: the AI that calls it reads a brief better than a rule here would, so `how_to_start` gives it the guide and every module's `use_when` and `avoid_when`.
  3. **It keeps a download of MechFrame** in the computer's cache folder: one bare repository, and a folder for each commit in use, never changed once there. It takes `released` (decision 0132), or `main` while there's none, and never goes back.
  4. **The download's own CLI does the work,** as a program of its own answering in JSON. So the code that copies and the files copied are always of one commit, however old the installed server is.
  5. **The plan first, by its code.** A tool that writes makes a dry run and answers with it and a code, made from the tool, its arguments, the site's commit and hand-merged files, MechFrame's commit and the whole plan. It writes only when called with that code and the same dry run comes out. Nothing is kept between the two calls.
  6. **Git is the undo.** A site that isn't in Git, or has changes not committed, isn't touched.
  7. **One folder.** It's started for a folder and writes nowhere else, links followed, and through no link into a folder it doesn't search (`node_modules`, `.venv`, `.git`). A whole home folder or disk is refused.
  8. **`add` brings in what a module requires,** first, in the same run, whole or not at all. A person who asks for a blog shouldn't learn that media comes before it by being refused.
  9. **The official Python SDK, `mcp` 2.x** (MIT), in `requirements-mcp.txt` and the extra `mechframe[mcp]`. `mechframe new` copies the other two requirements files into every site, and no site runs this.
- **Alternatives:**
  - *A server we host:* it couldn't write to someone's folder, and it would hold their work.
  - *TypeScript, started by `npx`:* the CLI is Python, so a second copy of its rules, or both languages to install.
  - *The files inside the package:* each update of MechFrame would be a release, and an upgrade needs the history to find what a site was given.
  - *Asking the client to confirm (MCP's elicitation):* not every AI tool shows it. The code works in all of them, and a client that asks before a tool runs still does.
  - *A tool for each CLI command, `create-owner` and `seed` too:* those run the site and touch its database.
- **Consequences:**
  - The server runs code it downloaded from MechFrame's repository. That repository is trusted already: its code is what a site is made of.
  - The code proves that the AI saw the plan, not that the person did. The tools' words ask it to show it and wait; the hints on each tool let a client ask too.
  - Nothing is published. It installs from the repository, for the owner's own sites, until the owner says otherwise.
  - The spec is 1.9, a minor.
- **See:** SPEC 12 and 17; `cli/mechframe/server.py`, `runs.py` and `download.py`; `cli/tests/test_server.py`, `test_download.py`, `test_dry_run.py`.
