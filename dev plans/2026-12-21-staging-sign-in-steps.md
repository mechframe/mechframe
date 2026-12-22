# Sign-in on staging: the owner's steps (M5h)

Written 2026-12-21 for the owner. You make each app and type its keys; the agent never does either. Keys go in
**https://vybesite.com/admin/settings/sign-in**, signed in as the owner, never in chat.

## The redirect addresses (checked 2026-12-21)

The kernel builds each one as `SITE_URL` + `/api/auth/oauth/<provider>/callback`
(`kernel/backend/kernel/auth/oauth.py`, `redirect_uri`). Staging's `SITE_URL` is `https://vybesite.com`: its home
page's canonical link, built from the same setting, reads `https://vybesite.com/`, and `www.` sends a 301 to it.

| Provider | Register exactly this | On staging now? |
| --- | --- | --- |
| Discord | `https://vybesite.com/api/auth/oauth/discord/callback` | Yes (kernel `dev.7`) |
| Google | `https://vybesite.com/api/auth/oauth/google/callback` | Yes |
| GitHub | `https://vybesite.com/api/auth/oauth/github/callback` | After VM Website takes `main` (`dev.8` or later) |

No trailing slash, no `www.`. Each card on Settings › Sign-in shows its address: check it matches before you save.
A launch on another domain needs that domain's address added in each app too.

## Discord (quickest)

1. https://discord.com/developers/applications → **New Application** → a name people will see (the site's) → Create.
2. **OAuth2** in the left menu. Under **Redirects**, **Add Redirect**, paste Discord's address, **Save Changes**.
3. Leave **Public Client** off: the site sends the secret from its server.
4. Copy the **Client ID**. Then **Reset Secret** and copy the secret: Discord shows it once.
5. Settings › Sign-in → Discord's card: paste the pair, Save. No bot, no scopes to tick (the site asks for
   `identify` and `email` itself).

## Google

1. https://console.cloud.google.com → a new project (e.g. the site's name).
2. **Google Auth Platform** → **Get started**: app name (shown on Google's consent screen), your support address,
   **Audience: External**, your contact address → Create.
3. **Branding:** home page `https://vybesite.com`, authorized domain `vybesite.com`. Leave the logo off: a logo
   asks Google to verify the brand first.
4. **Audience:** leave publishing status at **Testing** and add your own Google address under **Test users**.
   Only test users can sign in while it's Testing; publish before the launch (the site asks only for `openid`,
   `email` and `profile`, Google's basic scopes).
5. **Clients** → **Create client** → **Web application** → a name → under **Authorized redirect URIs** add Google's
   address (JavaScript origins aren't needed) → Create.
6. The dialog shows the client ID and secret. Google won't show the secret again once it closes: paste the pair
   into Settings › Sign-in → Google's card straight away, then close it.

## GitHub (after the take): test it, then clear it

The owner's call (2026-12-21): GitHub is tested on staging, then switched off again, since the site shows no GitHub
(VM Website's boards). While its keys are in, "Continue with GitHub" shows on `/sign-in` and `/account`: tell
VM Website before, so its checks don't count that as a fault.

1. github.com → your picture → **Settings** → **Developer settings** → **OAuth Apps** → **New OAuth App**
   (an OAuth app, not a GitHub App).
2. Application name; Homepage URL `https://vybesite.com`; **Authorization callback URL** GitHub's address. Leave
   **Enable Device Flow** off → Register application.
3. Copy the **Client ID**, then **Generate a new client secret** and copy it: GitHub shows it once.
4. Settings › Sign-in → GitHub's card: paste the pair, Save.
5. After the check below, in this order:
   - `/account` → Connected accounts → **Disconnect** GitHub. The row stays listed after its keys are gone, so
     disconnect it first.
   - Settings › Sign-in → GitHub's card → **Remove the saved keys**. The host's variables come back into use
     then; VM Website records none for sign-in, so GitHub goes off. The agent checks that
     `https://vybesite.com/api/auth/oauth/providers` no longer lists it.
   - Keep the OAuth app on GitHub, or delete it there: nothing on the site uses it any more.

## The check, for each provider

1. Signed in as the owner: `/account` → Connected accounts → connect the provider (the site asks for your password
   or passkey first), approve at the provider, and see it listed.
2. Sign out. `/sign-in` → Continue with the provider: you're signed in as the owner.
3. Tell the agent what you saw (a notice's words if one shows: `oauth=failed`, `unverified` or `taken` in the
   address bar says which). VM Website then checks both pages. A fault becomes a failing test in MechFrame first.

## Result

- **Discord and Google work on staging** (2026-12-21, kernel `dev.7`): the owner made both apps, saved the keys,
  connected each from `/account` and signed in with Continue with… ("both worked"). The agent read
  `https://vybesite.com/api/auth/oauth/providers` the same day: Google and Discord, nothing else. VM Website checked
  the pages read only (its Dev 55, `dev plans/2026-12-21-staging-sign-in-check.md` there): `/sign-in` and `/sign-up`
  at 1440 and 390, `/account`'s two Connected accounts rows, and Settings › Sign-in's two cards with their addresses.
  No fault; Discord's plain button is `dev.7`'s, and #287 brings its Blurple at the take.
- **GitHub:** the owner said "Take main now" (2026-12-21); VM Website takes `main` at 8e5243fc (kernel `dev.9`:
  #285, #287, and the side lane's #283), then the test-then-clear above. VM Website took it as its 45bc5b6 (GitHub's
  card drawn on AdminSignIn first) and deployed it at 17:52 UTC; nothing moved on its 49 pages, and Discord's button
  is Blurple with its mark. The agent read staging after: `/api/kernel/health` ok at `0.1.0-dev.9`, providers Google
  and Discord only, so GitHub is off until its keys are saved.
- **GitHub works on staging** (2026-12-21, kernel `dev.9`): the owner made the OAuth app, said "GitHub ready" (the
  agent told VM Website first) and saved the keys; the agent read providers: Google, Discord and GitHub. The owner
  connected GitHub from `/account`, signed out and signed in with Continue with GitHub ("It worked"). Then cleared,
  as the owner chose: GitHub disconnected on `/account`, then Remove the saved keys ("Cleared"); the agent read
  providers after: Google and Discord only, so no host variable holds GitHub either. The OAuth app stays on the
  owner's GitHub, unused, for the live site.

Sources: [Google Auth Platform](https://support.google.com/cloud/answer/15544987?hl=en),
[Google web client setup](https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid),
[Discord account linking on web](https://docs.discord.com/developers/discord-social-sdk/development-guides/account-linking-on-web),
[GitHub: creating an OAuth app](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/creating-an-oauth-app).
