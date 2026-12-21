# 0113: Signing in with GitHub

- **Date:** 2026-12-20
- **Status:** Decided; applied with its PR. The owner chose GitHub as the provider after Discord on 2026-12-20 ("GitHub next"), among Apple, Microsoft and GitHub. The contract is `dev plans/contracts/k2-oauth.md`, its "Changes after approval" item 12; §2 and §7 already asked for GitHub's verified primary address alone.
- **Context:**
  - Decision 0112 gave a provider that isn't OpenID a reader of its own (`oauth._READERS`), Discord's first.
  - GitHub's OAuth apps (docs read 2026-12-20, `docs.github.com`: "Authorizing OAuth apps", "REST API endpoints for users" and "for emails"):
    - authorize at `https://github.com/login/oauth/authorize`, with PKCE (S256);
    - the code goes to `https://github.com/login/oauth/access_token` with `client_id` and `client_secret` as the form's fields, and the answer is JSON only when `Accept` asks for it;
    - `GET /user` gives `id`, an int64, with `login` and `name`. Its `email` is the public address, which proves nothing;
    - `GET /user/emails` needs the scope `user:email` and lists each address with `primary` and `verified`, in pages: 30 unless `per_page` asks for more, 100 at most;
    - the REST API's version is the header `X-GitHub-Api-Version`; `2026-03-10` is the newest, and a request without it gets `2022-11-28`.
- **Decision:**
  1. **GitHub is an OAuth app:** `oauth.GITHUB`, the code flow with PKCE (S256), scope `user:email`, no nonce. A `Provider` now names how its client proves itself at the token endpoint (`token_auth`): HTTP Basic, as before, for Google and Discord; the form's body for GitHub. Authlib asks for the token as JSON.
  2. **Who signed in is `/user`**, read with the access token the exchange just gave, server to server; the token isn't kept (14.2). The subject is its `id`, a positive number below 2^63, kept as digits. Anything else is `user_id`. The name is `name`, else `login`.
  3. **The address is the one `/user/emails` marks `primary`,** read the same way, 100 at a time until it's found, a short page being the last, ten pages at most (`GITHUB_EMAILS_PAGES`), verified only when its `verified` is JSON's `true`. `/user`'s `email` and every other address in the list never count, so a verified spare address can't link the account it belongs to (14.3). No primary address is `no_email`.
  4. **Each read asks for `application/vnd.github+json` at API version `2026-03-10`** (`oauth.GITHUB_API_VERSION`), so GitHub's moving default can't change the answer's shape. GitHub keeps a version for at least 24 months after the next.
  5. **A read that fails names which:** `user_refused`, `user_unreadable` or `user_failed:<error>` for `/user`, and the same with `emails_` for the list. A spent code, which GitHub answers with 200 and an `error`, is `code_refused`. Each is audited and lands where any provider's failure does.
  6. **The keys** are `OAUTH_GITHUB_CLIENT_ID` and `OAUTH_GITHUB_CLIENT_SECRET`, or a pair the owner saves in Settings › Sign-in, which wins, as Google's (decision 0095). That page gains GitHub's card on its own.
  7. **The button is words alone, "Continue with GitHub",** until a board draws GitHub's mark, as Discord's (decision 0112).
- **Alternatives:**
  - **A GitHub App** in place of an OAuth app. Not taken: its user tokens expire and refresh, and it reads addresses the same way. An OAuth app is what "Sign in with GitHub" asks of the owner, with one callback address.
  - **The scope `read:user` too.** Not taken: `/user`'s public fields (`id`, `login`, `name`) need no scope, and `user:email` is the only one the address needs.
  - **No API version header.** Not taken: the default moves as old versions retire.
- **Consequences:**
  - The kernel is `0.1.0-dev.8`. No module calls anything new, so `tests/test_kernel_requires.py` has no row for it. There is no migration.
  - The owner makes an OAuth app (GitHub, Settings › Developer settings › OAuth Apps › New OAuth App), with the site's address as its Homepage URL and the redirect address Settings › Sign-in shows (`SITE_URL` + `/api/auth/oauth/github/callback`) as its Authorization callback URL, and types its client id and a new client secret.
  - The harness's `FakeGitHub` answers GitHub's token, `/user` and `/user/emails` addresses, refusing a client that sends its keys any other way; no suite reaches GitHub.
- **See:** decisions 0095 (outside sign-in), 0111 (the pages), 0112 (Discord), and `dev plans/contracts/k2-oauth.md`.
