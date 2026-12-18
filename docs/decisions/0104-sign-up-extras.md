# 0104: A name, the news and Send it again on Create an account

- **Date:** 2026-12-17
- **Status:** Decided; applied with its PR. The owner approved the contract's seven answers as recommended on 2026-12-17. The contract is `dev plans/contracts/signin-pages.md`, parts B and C.
- **Context:**
  - VM Website's Auth board asks for a name on Create an account, offers "Send me news and releases" under the password, and has "Send it again" on Check your email (SI16, SI17 and SI21). The kernel's form asked for an email and a password, and a lost email meant signing in to ask for another link, which nobody would guess.
  - A sign-up must never say whether an address has an account (SPEC 14.6), and anyone can type someone else's address into the form.
- **Decision:**
  1. **`POST /api/auth/sign-up` takes `name` and `news`.** The name follows the Profile page's rules, and is asked, never required. An account already at the address keeps its own name, and the answer is the same.
  2. **One yes for both.** `news` waits on the confirmation link's row (`auth_token.data`). That link's email says "Confirming also signs you up for our news. You can stop it from any email.", and pressing it emits `auth.news.requested` v1 `{user_id, email, name}`. The address is proven by then, so a listener asks nothing more.
  3. **Only a link whose own email said so.** A password reset, an accepted invite and a changed address confirm the address without the event: someone else may have ticked the box, and those emails never mention it (Codex on #266).
  4. **The box is a module's,** through the slot `auth.sign_up`, its part given `{news, onNews}`. campaigns 0.1.3 fills it while its sign-ups are open and hears the event. Where no module hears it, `news` is dropped and no email mentions it.
  5. **"Send it again" posts the same form.** For an address whose account is unconfirmed, the account's own password gets a new link in place of the notice, and the last link is voided. It waits 60 seconds after the last one, and 3 mails to one address in 15 minutes is the most. The form stays in the page's memory until the person leaves it.
  6. **One Argon2 run either way:** a hash for a new address, a check for one that has an account, so the time says nothing. A kept hash made with other parameters than the site's now isn't checked, since that takes its own time: its owner gets the notice, and signing in makes the hash again.
- **Alternatives:**
  - **campaigns' own confirmation email beside the account's.** Not taken (the owner): two emails with two links at once, and many people press only one.
  - **A public route that resends by address.** Not taken (the owner; decision 0023 stands): anyone could send mail to any address, and the page needs no more than the form it already has.
  - **The name required.** Not taken (the owner): an account needs none, and every field costs sign-ups.
- **Consequences:**
  - The kernel is `0.1.0-dev.5`, and campaigns 0.1.3 needs it. There is no migration.
  - campaigns never subscribes an address set aside, and a delivery that comes after the account was deleted is dropped, so an erased person isn't put back.
  - A site that rewords `kernel.verify_email` rewords `kernel.verify_email_news` and `kernel.verify_email_again_news` too, or their readers get the kernel's words.
- **See:** decisions 0020 and 0023 (the link and asking for another), 0061 (the name's rules), 0079 (`auth.user.verified` names its address) and 0103 (the site's own parts).
