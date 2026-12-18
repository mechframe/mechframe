# 0103: A site's own parts of the sign-in pages

- **Date:** 2026-12-17
- **Status:** Decided; applied with its PR. The owner approved the contract's seven answers as recommended on 2026-12-17. The contract is `dev plans/contracts/signin-pages.md`, part A.
- **Context:**
  - The sign-in pages draw one picture, Settings' logo, as the mark beside the site's name and as the round art beside the form. Their words are the kernel's, and the footer says the site's name.
  - VM Website's Auth board has a drawn mark apart from its art, a line under the art, its own words on Create an account, and a company's name in the footer (SI12 to SI15).
- **Decision:**
  1. **`defineSite` takes `signIn: { mark, art, signUp, copyright }`**, each part optional. What a site leaves out stays as it was.
  2. **The parts are fixed.** The kernel keeps the sizes, the phone layout, the forms and what a screen reader hears: the mark and the art are decoration, and the line under the art is words on the page.
  3. **A mistake is refused as `defineSite` is checked:** a `mark` that isn't a component, an `art.src` that isn't an imported picture, a path on this site or an `https:` address, empty words, or a `copyright` with a © of its own.
  4. **A mark that fails to draw is left out,** and the page stays, so a site's drawing can't stop anyone signing in.
- **Alternatives:**
  - **Parts in Settings › Site.** Not taken (the owner): more settings for every site, a mark that must be a picture, and a page that can drift from the site's header, which is code.
  - **The site's own components for the whole side panel and footer.** Not taken (the owner): each site would test its own sign-in page, and a mistake there could stop people signing in.
- **Consequences:**
  - The kernel is `0.1.0-dev.4`. No module calls this, so none needs the new build.
  - SPEC 8 gains a paragraph, and the template's `site.ts` names it. A site made before takes it with `mechframe upgrade kernel`.
  - `kernel/tests/e2e/auth-boards.spec.ts` measures it at 1440 and 390 on the harness's frame page, whose site gives all four.
- **See:** decisions 0048 (the site's own pages) and 0098 (`accountPages`).
