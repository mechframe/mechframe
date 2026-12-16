# 0107: Dates in US order everywhere, and a module's words fit any site

- **Date:** 2026-12-14
- **Status:** Decided; applied with its PR. The owner's picks, 2026-12-14 ("All A"), each as recommended: US dates everywhere, "Talk with other members, live." and "Only some members can post here."; then "yes to Messages", its line as "Talk one to one with other members."
- **Context:**
  - A date followed the reader's browser in 16 places and was in US order in others (`TimeAgo` since 2026-11-29, downloads, featured, shop's receipt), so one page could show both to a visitor whose browser writes the day first. The server wrote the day first in the security mails, in blog's line and in social's refusal, for everyone, and `2026-12-14` in blog's and pages' server copies.
  - community spoke for the first site built with it: "the collective", "music, art and battles", "the artists and other fans".
  - In media, a video's panel had two buttons named "Replace": one for its file, one for its captions.
- **Decision:**
  1. **A date a person reads is in US order,** "December 14, 2026", on every page, in every mail and in every answer. SPEC 8 says so, ESLint refuses a date formatted with no locale named, and `tests/test_us_dates.py` one with the day first in the server's code or in a string. A time keeps its form: the reader's own zone on a page, and UTC, named, in a mail.
  2. **community's own words fit any site,** and a site gives its own through hook 12 (decision 0082): `Options(lead=, messages_lead=, some_post=, artists_only=)`. They're the site's code's, not a setting, since they go with the pages it's designed with.
  3. **The captions' buttons say what they act on** to a screen reader: "Replace captions" and "Remove captions". The words on them stay "Replace" and "Remove" (the owner, 2026-12-15, "A: short words", once VM Website measured the long ones: they stacked, and the panel grew by 42 px).
- **Alternatives:**
  - **Each reader's own order.** Not taken (the owner): the sites are in English for US readers, and mails can't know a browser's order, so the two would never agree.
  - **The words as settings on the admin.** Not taken: the owner of a site doesn't ask to change them, and the page's design measures them.
  - **The words in the web's `defineSite`.** Not taken: the server copy says the same line to crawlers, so the server has to know it.
- **Consequences:**
  - blog 0.1.12, campaigns 0.1.2, community 0.3.1, media 0.2.8, pages 0.1.3 and social 0.1.2. The kernel's contract is unchanged, so it stays `0.1.0-dev.3`.
  - A site that wants community's old words gives them as options when it takes 0.3.1.
  - community's line comes with its page's first answer. Until then a first page keeps the head the server wrote, and one reached from another page has its title and address at once and no description (VM Website's WD1). The page draws its heading alone until then, as blog's and pages' wait for theirs: the line's width says whether the buttons fit beside it, so a page drawn without it moved by up to 107 px (WD2 and WD5).
  - Counts ("1,204 members") still follow the reader's browser: nobody has asked for them.
  - The admin sidebar's "Collective" section stays: it's the admin boards', and roster's and portfolio's pages sit in it.
- **See:** decisions 0040 (the admin shell), 0069 (`TimeAgo`), 0082 (hook 12) and 0085 (community).
