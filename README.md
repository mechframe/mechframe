# MechFrame

A library of reusable website modules that any AI agent can pick from and copy into a site's repo. Point an agent at this repo, describe the site in a few sentences, and it chooses the modules, copies them in and wires them together.

- **The contract:** [`SPEC.md`](SPEC.md)
- **For an agent building a site:** [`AGENT-GUIDE.md`](AGENT-GUIDE.md)
- **To build a site by asking your AI tool:** the MCP server, [`cli/README.md`](cli/README.md#the-mcp-server)
- **Putting a site on Railway or another host:** [`docs/HOST-VARIABLES.md`](docs/HOST-VARIABLES.md), every variable the kernel and each module read
- **For an agent working on MechFrame itself:** [`CLAUDE.md`](CLAUDE.md) / [`AGENTS.md`](AGENTS.md), then [`KICKOFF.md`](KICKOFF.md)

## How it works

1. **Kernel.** Every site gets the same core: auth, users and roles, settings, database, email, notifications, storage, events and jobs, moderation, audit, security and module switches.
2. **Modules.** Each feature is a folder with a manifest (`module.json`), a backend, a web front end, migrations and tests. Agents pick modules by the `use_when` and `avoid_when` lines in each manifest.
3. **Recipes.** Preset module lists for common kinds of site (a local business, an artist or band, a SaaS landing, a community, a shop, a publication).
4. **Copy-in.** `mechframe add <module>` copies a module into a site and records it in the site's lock file. Sites own their copies; `mechframe check` says what is behind and `mechframe upgrade` brings later fixes across.

## Stack

FastAPI, Pydantic v2, async SQLAlchemy and Postgres on the backend; React 19, Vite and TypeScript on the front end; design tokens as CSS variables. See `SPEC.md` section 2.

## Status

The spec is v1.0 (decision 0091), and the kernel and its first 18 modules are built; blog, community and payments are `stable`, the rest `experimental`. The first site built on MechFrame is the new Vibrant Mindz site, on its way to launch. Progress is in `docs/PROGRESS.md`, and decisions are in `docs/decisions/`.

## License

Proprietary, VybeCode Software. Selected modules may be released under MIT (decision 0008).
