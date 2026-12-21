# 0112: Signing in with Discord

- **Date:** 2026-12-19
- **Status:** Decided; applied with its PR. Amended 2026-12-20 (item 7: Discord's mark and colours, VM Website's KS12). The owner chose Discord as the provider after Google on 2026-12-19 ("Discord first"), of Apple, Microsoft, GitHub and Discord. The contract is `dev plans/contracts/k2-oauth.md`, its "Changes after approval" item 11.
- **Context:**
  - K2 step 9 built Google and left the other four, one small change each (decision 0095). The exchange refused any provider that isn't OpenID (`not_openid`).
  - Discord publishes an OpenID discovery document (`https://discord.com/.well-known/openid-configuration`, read 2026-12-19), but its OAuth2 docs list no `openid` scope and name no ID token's claims. What they do document is `GET /users/@me` with the `identify` and `email` scopes: `id`, `email`, and `verified`, "whether the email on this account has been verified". An account made with a phone alone has no address.
- **Decision:**
  1. **Discord is a provider that isn't OpenID:** `oauth.DISCORD`, the code flow with PKCE (S256) and the client's secret as HTTP Basic, scopes `identify email`, no nonce. Authorize at `https://discord.com/oauth2/authorize`, the token at `https://discord.com/api/oauth2/token`.
  2. **Who signed in is read from `https://discord.com/api/v10/users/@me`** with the access token the exchange just gave, server to server; the token isn't kept (14.2). Each provider that isn't OpenID has its reader in `oauth._READERS`, so GitHub's comes the same way.
  3. **The subject is Discord's `id`, digits only** (a snowflake, 1 to 20 of them). Anything else is refused (`user_id`), as is an answer that isn't 200 (`user_refused`), isn't a JSON object (`user_unreadable`), or doesn't arrive (`user_failed:<error>`). Each is audited: a sign-in lands on `/sign-in?oauth=failed`, a link on its `next` with `oauth=failed` (`/account?oauth=failed` by default), as for any provider (`k2-oauth.md`'s item 3).
  4. **The address counts as verified only when `verified` is JSON's `true`:** missing, the word, a number or null is an unverified address, which links nothing and makes no account (SPEC 14.3; `k2-oauth.md`'s item 4). No address is `no_email`.
  5. **The name kept at first use** is Discord's `global_name`, else its `username`.
  6. **The keys** are `OAUTH_DISCORD_CLIENT_ID` and `OAUTH_DISCORD_CLIENT_SECRET`, or a pair the owner saves in Settings › Sign-in, which wins, as Google's (decision 0095). That page gains Discord's card with no change of its own: it lists every provider the kernel has.
  7. **The button is words alone, "Continue with Discord",** in the kit's own button: a provider without a mark already is (decision 0111). Discord's own mark and colour wait for a board that draws them, as Google's did.
     - *Amended 2026-12-20 (VM Website's KS12, canvas 182's Auth, Account and AdminSignIn boards, on the owner's word):* the button is Discord's Blurple, `#5865F2`, fill and 1 px edge, with white words (4.61:1), pinned on hover as Google's are, in the same 54 px pill. Its mark is Discord's own white Symbol, `Discord-Symbol-White.svg` from discord.com/branding byte for byte (`kernel/web/src/auth/discord-symbol-white.svg`), never redrawn or recoloured, filling the 20 px box across, 20 by 15. The colours are two more required theme tokens, `color.provider.discord-fill` and `color.provider.discord-words`, the same on every theme, so the kernel is `0.1.0-dev.9`.
- **Alternatives:**
  - **Discord's ID token.** Not taken: it's undocumented, so its claims (`email_verified` above all) could change without notice. `/users/@me` is what Discord documents.
  - **Discord's mark and Blurple now.** Not taken then: no VM Website board drew Discord yet, and a board-drawn change lands only once measured. Taken on 2026-12-20, once the boards drew it (item 7, amended).
  - **Accepting the word "true" for `verified`,** as the ID token path does for providers that write it. Not taken: Discord writes a boolean, and anything looser widens the one check that keeps a stranger's account from linking.
- **Consequences:**
  - The kernel was `0.1.0-dev.7`: no module calls anything new, so `tests/test_kernel_requires.py` had no row for it. Item 7's amendment makes it `0.1.0-dev.9`, with a row there for Discord's two tokens. There is no migration: `auth_identity` holds any provider's identity.
  - The owner makes a Discord application (discord.com/developers/applications), adds the redirect address Settings › Sign-in shows (`SITE_URL` + `/api/auth/oauth/discord/callback`) under OAuth2's Redirects, and types its client id and secret.
  - The harness's `FakeDiscord` answers Discord's token and `/users/@me` addresses; no suite reaches Discord.
- **See:** decisions 0095 (outside sign-in), 0111 (the pages), and `dev plans/contracts/k2-oauth.md`.
