# __SITE_NAME__

A website made with [MechFrame](https://github.com/mechframe/mechframe): its kernel (accounts, sign-in, the admin, settings, mail, jobs and the public pages' server copy), the modules this site has, and its own pages. `mechframe.lock.json` records what was copied in, and from which version.

## Where things are

| Path | What |
| --- | --- |
| `backend/app/` | This site's backend: `main.py` builds the app, `modules.py` lists its modules, `site/pages.py` its own pages' server copy, `site/options.py` what its code gives its modules |
| `web/src/site/` | This site's own pages (`site.ts` lists them) |
| `backend/kernel/`, `backend/modules/`, `backend/migrations/`, `web/src/kernel/`, `web/src/modules/` | Copied from MechFrame: change them only when settings, slots and events can't do it |
| `web/src/theme/tokens.css` | The theme's design tokens |
| `backend/tests/`, `web/src/site/*.test.tsx`, `web/e2e/` | The site's tests |

## Working on it

In PowerShell, from this folder. On a Mac or Linux, write `python3.12` (or a newer one) for `py -3.12`, `.venv/bin/python` for `.venv\Scripts\python.exe`, `export NAME=value` for `$env:NAME = "value"` and `&&` for `;`. Every Python command runs with `backend` on the path: set it once per terminal.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install --require-hashes -r requirements.txt -r requirements-dev.txt
$env:PYTHONPATH = "backend"
docker compose up -d db
```

Copy `.env.example` to `.env`, set `DEBUG=true`, `SITE_URL=http://localhost:8000`, a blank `CLIENT_IP_HEADER=`, and fill in `SECRET_KEY` and `ENCRYPTION_KEYS` (the file says how). Then:

| What | Command |
| --- | --- |
| Migrate the database | `.venv\Scripts\python.exe -m app.migrations upgrade` |
| Run the backend | `.venv\Scripts\python.exe -m uvicorn app.main:app --reload` |
| Install and run the web app (another terminal) | `cd web; npm ci; npm run dev` (http://localhost:5173) |
| Build the web app the backend serves | `cd web; npm run build` |
| The first owner | `.venv\Scripts\python.exe -m app.owner <email>`, or `mechframe create-owner <email> --site <this site's folder>` from MechFrame's checkout: it prints a one-time link to set the owner's password, valid 30 minutes. Run it again for a new one |
| Seed data, for a demo or a review, never the live site | `$env:MECHFRAME_ALLOW_SEED = "1"; try { .venv\Scripts\python.exe -m app.seed } finally { Remove-Item Env:MECHFRAME_ALLOW_SEED }` (on a Mac or Linux, `MECHFRAME_ALLOW_SEED=1 .venv/bin/python -m app.seed`), so the permission ends with the run; or the same around `mechframe seed --site <this site's folder>` from MechFrame's checkout: every module's seed data, then the site's own (`backend/app/site/seed.py`). A second run leaves the same rows; it records another `kernel.seed.ran` audit entry and stores the images again, the same bytes over whatever is at a seed key (`<id>/seed/`). The variable is read from the environment only, never `.env`, and `.railway/railway.ts` never sets it |
| Python tests, lint, types | `.venv\Scripts\python.exe -m pytest`, `-m ruff check .`, `-m black --check .`, `-m mypy` |
| Web tests, lint, types | `cd web; npm test; npm run lint; npm run typecheck` |
| End-to-end tests | `cd web; npx playwright install chromium` once, then `npm run build; npm run e2e`, with `TEST_DATABASE_URL` set |
| What this site edited, and what is behind | with MechFrame's MCP server, `check_site`; or from MechFrame's checkout: `python -m mechframe check --site <this folder>` |
| Take MechFrame's changes | with MechFrame's MCP server, `update_site`; or from MechFrame's checkout, after `git fetch` there: `python -m mechframe upgrade all --site <this folder>` (add `--dry-run` to see what it would do first). It takes the kernel, the template and every module at once; name `kernel` or a module's id instead for one alone. Where this site and MechFrame changed the same lines of a file, or this site edited a copied one, it stops with nothing written but a diff for each in `.mechframe/upgrade/`: merge each, then run it again with `--merged <path>` for every one |

The tests use their own databases on `TEST_DATABASE_URL`'s server (`postgresql://site:site@localhost:5432/postgres` by default, compose.yaml's).

## Deploying

The `Dockerfile` builds the web app and runs the backend on the `PORT` the host gives, reading the proxy's headers. On Railway, `.railway/railway.ts` describes the site as code: the `web` service built from the Dockerfile, with `python -m app.migrations upgrade` before each deploy (a migration that fails stops it), the health check `/api/kernel/health`, `CLIENT_IP_HEADER=X-Real-IP`, `FORWARDED_ALLOW_IPS=*` and `DATABASE_URL` from a `postgres` beside it. Railway doesn't read the file on deploy: it's applied with Railway's CLI (5.42.1 or newer), by the site's owner, from this folder:

```powershell
npm ci
railway init --name <project>
railway config plan
railway config apply
```

`railway init` makes the project and links this folder to it (`railway link` for one that exists). On Windows, from Git Bash, the SDK can't find the CLI through npm's shim: run each `railway config` command as `env "_=$RW" "$RW" config plan`, with `RW="$(cygpath -w "$(npm root -g)/@railway/cli/bin/railway.exe")"`.

Then, in Railway's dashboard, type its secrets into Variables: `SITE_URL`, `SECRET_KEY`, `ENCRYPTION_KEYS`, and mail and storage if the site uses them. Every key is typed by the site's owner into the host, never committed.

Once it's live, make the owner in the service's own shell, where its database and secrets are: `railway ssh`, then `python -m app.owner <email>`. Open the link it prints within 30 minutes and set the password.

**A variable on the `web` service that `railway.ts` doesn't list is deleted by the next apply,** which the plan marks as destructive. Add a new setting to the file first, as `preserve()` when its value is typed into Railway.

**A migration marked `destructive = True` stops the deploy** once its module is in the database: the pre-deploy step exits 2, names it and leaves the database as it was, and the live deploy keeps serving. Back the database up and read the migration. Then, from this folder at the new commit, with `DATABASE_URL` set to one that reaches the database from your machine (the `postgres` service's `DATABASE_PUBLIC_URL`, behind its TCP proxy), run the command it printed with this site's own Python: `$env:PYTHONPATH = "backend"`, then `.venv\Scripts\python.exe -m app.migrations upgrade --confirm-destructive <revision>`. Then redeploy. Never add the flag to the deploy command: it names each revision, so a later one would stop the deploy again.

## Updates

This site can take MechFrame's changes by itself. Each night `.github/workflows/update.yml` takes what's new, runs every check this site has on it, copies the database, puts it live and reads the site's pages for five minutes. If a page that answered before stops answering, the version before goes back, with everything people did in between. `main` is always what's live. GitHub sets the hour: a scheduled run can start much later than the workflow says, so an update may land in the day. The newest five of the copies it made are kept.

**It asks first** for anything that touches the design, a setting or money, and for what it can't do by itself. It opens one issue in this repository that says what the update is, why it waits and how to say yes. Nothing goes live until then.

It's off until the site's owner turns it on, in the repository's Settings, under Secrets and variables, then Actions:

| Name | Kind | What it is |
| --- | --- | --- |
| `RAILWAY_TOKEN` | secret | A project token, for this site's environment alone. Railway makes it, on the project's Settings, Tokens; a random value made for a variable isn't one |
| `SITE_URL` | variable | The site's address, `https://` and all |
| `MECHFRAME_UPDATES` | variable | `on`. Anything else, and nothing runs |

Four more are for a site that differs: `RAILWAY_SERVICE` and `RAILWAY_DATABASE`, the names of its two services when they aren't `web` and `postgres`; and for one behind a password, `WALL_PATH`, the path its form is sent to, with the secret `WALL_PASSWORD`. `MECHFRAME_FOLLOWS` is the MechFrame branch it takes from: `released`, what a test site ran well first, unless it says otherwise. **Never set it to `main` on a real site:** that's for a test site, where nothing is real, and a change to the design or money goes live there with nobody asked.

Leave the `web` service unconnected to this repository in Railway: the job deploys, so a connected one would deploy everything twice.

**To put this site's own change live** without a computer, merge it into `main`, then run the workflow by hand (Actions, Update from MechFrame, Run workflow) with *Put what's on main live* ticked. It works with updates off too. If the pages don't answer after that, it says so and leaves it: go back by reverting the change and running it again.

**If an update was put back,** `backend/migrations/ahead.json` may be there. It says the database is ahead of the code on purpose, and the next update takes it away. Leave it alone until then.
