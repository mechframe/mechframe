# 0150: a module asks an outside address through the kernel's guard, and `link-check` finds dead links

- **Date:** 2026-12-30
- **Status:** Decided; applied with its PR. The owner rated the module Must on 2026-12-29 and asked for it to be built on 2026-12-30.
- **Context:**
  - Links rot: a page is renamed, a video taken down, a friend's site let go. Nobody at a site finds out but a visitor.
  - Checking one means asking an address somebody typed. A site that does that can be made to ask its own host's insides, a cloud's metadata or the database's private network (SSRF). SPEC 7 has named a guard against it since v0.1 and nobody had built one, since no module needed it.
- **Decision:**
  1. **`kernel.outside`**, the guard. `outside.client()` is an httpx client that looks each request's host up once, refuses it unless every address found is a public one, however it's written, and connects to the address it looked up, so a name can't answer one thing to the check and another to the connection. `http` and `https` on their own ports, no sign-in in the address, no proxy, no cookie, and no move followed by itself. `Refused` and `NoSuchHost` are httpx's own errors. `outside.use(transport)` stands in for the internet in tests.
  2. **A module that asks an address a person typed does it through that alone.** The ones that ask an address of their own (Buffer's, YouTube's, Stripe's) stay as they are.
  3. **The module `link-check`** reads every listed page's links, pictures and share picture, and says which go nowhere, where they are and what puts them right (`dev plans/contracts/link-check.md`).
- **The choices that are easy to change later:**
  - *It says and links; it changes nothing.* An address swapped across pages by itself could put a wrong one everywhere.
  - *Careful before it says "broken":* asked twice, two days for a site that's down, and a site that turns checkers away is "Couldn't tell".
  - *Once a week for a good link,* once a day for one with trouble.
  - *No email.* The dashboard says it.
- **Alternatives:**
  - *The address checked first and asked after:* the name is looked up again to connect, and may answer differently then. Here the address that was checked is the one connected to.
  - *A service that crawls the site:* a monthly bill, and a site still being built has a wall in front.
- **Consequences:**
  - A site with the module asks other sites, a little: one request at a time to each host, a second apart, under the name `MechFrame link check`.
  - Nothing in the tests or the harness asks the internet: `harness/fake_outside.py` answers.
  - The spec is 1.15, a minor. The kernel is `0.1.0-dev.20`.
- **See:** SPEC 6 and 7; `kernel/backend/kernel/outside.py`; `kernel/tests/test_outside.py`; `modules/link-check/MODULE.md`.
