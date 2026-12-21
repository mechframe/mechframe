# 0114: Signing in with Apple and Microsoft, set aside

- **Date:** 2026-12-20
- **Status:** Decided by the owner on 2026-12-20: "For now we're not going to do either microsoft or apple because they're both insane amounts of frustration to set up on my end." It amends `dev plans/contracts/k2-oauth.md` (approved 2026-12-07; "Changes after approval", item 13) and SPEC 14.2.
- **Context:**
  - The contract planned five outside providers for K2 step 9, one small PR each. Google (decision 0095), Discord (0112) and GitHub (0113) are in.
  - Each provider's app is the owner's to make, in the owner's own account with that provider. The kernel's side is small. The setup is what costs:
    - **Apple:** a paid Apple Developer membership; an App ID, a Services ID and a key; a client secret that is a JWT the site signs, which lasts six months at most and must be made again; the callback a cross-site `POST`; the name sent only at the first sign-in; relay addresses.
    - **Microsoft:** an app registration in Entra ID with its tenant and account types; a client secret that expires and must be replaced; and the `email` claim, which Microsoft says not to trust for authorization, so a verified address needs its own reading.
- **Decision:**
  1. **Apple and Microsoft are set aside.** No PR builds either until the owner asks for one. Step 9 is done when Google, Discord and GitHub sign in on staging with the owner's keys.
  2. **Nothing already built changes.** The kernel's `PROVIDERS` holds Google, Discord and GitHub. SPEC 14.3's rules for Apple (relay addresses as given, the name kept from the first sign-in) stay, for when Apple comes.
  3. **When the owner asks for one,** it's its own PR from the contract's rows, its tests first, as Discord's and GitHub's were. The steps to make the provider's app go to the owner one at a time.
- **Alternatives:**
  - **Build them now and leave them switched off.** Not taken: code with no keys to try it against is checked only against a fake, and Apple's secret and Microsoft's address rules are where the faults would hide.
  - **Microsoft only.** Not taken: the owner set both aside.
- **Consequences:**
  - The sign-in page offers Google, Discord and GitHub, each where the site has its keys.
  - The v1.0 gate's K2 row waits only on the three providers working on staging.
- **See:** decisions 0095, 0112 and 0113, and `dev plans/contracts/k2-oauth.md`.
