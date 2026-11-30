# Next session, main lane (M4q): comments 0.1.1 to the boards, then media's videos

Run from `C:\DEV\AI-DevKit`, the main checkout, on `main`. Follow this file from section 4. The project is in `CLAUDE.md`.

## 2. Rules not in a CLAUDE.md

- **You're the main lane** ("Two lanes" in `CLAUDE.md`). Tell the side lane before and after every e2e run.
- **Yours:** comments, media, discography, the kit, and the kernel apart from hook 12. featured becomes yours once the side lane's featured 0.2.0 lands.
- **The side lane's:** hook 12 (`create_app(options=)`) and featured 0.2.0. Tell it before you edit the kernel's `__init__.py`, `modules.py`, `app.py`, the module schema, or SPEC 6 to 8.
- **VM Website:** send its newest Dev session each PR number at the push and the landing. Never edit `C:\DEV\VM Website`.
- **The owner's call:** contract changes, Railway, CI's security gates, third-party accounts, and removing worktrees.

## 3. State (verify it)

Checked 2026-11-29, about 12:45 Eastern (17:45 UTC):
- **`main`:** c3c49e9 (#178), then this handoff's docs PR (`docs/m4p-handoff`). Land that first if it's still open.
- **Open:** #179 (`feat/refs-uses-uploads`), hook 11's uses and uploads.
  - Its local suites were green: 4,189 Python and 1,304 web tests.
  - CI and Codex were pending. Auto-fix is on.
- **Worktrees:** `discography-0-1-0` (detached), and the side lane's `roster-contract-owner-a7eeaa`.
- **Versions:** comments 0.1.0, reactions 0.2.0, blog 0.1.9, discography 0.1.5, embeds 0.1.2, featured 0.1.0, media 0.1.4, roster 0.1.0.
- **Progress:** 82% (51 of 62). Step 2b is the video contract. Step 3 stays "next" until VM Website's board checks of comments and roster pass.
- **Review bots:** cubic is out of quota until 18 December. CodeRabbit is sometimes rate-limited. Ask Codex again with a PR comment, `@codex review`.

## 4. The job, in order

1. **Land #179** by fast-forward, once CI is green and Codex has no open findings.
2. **Comments 0.1.1, VM Website's board check.** Every item is measured in `C:\DEV\VM Website\dev plans\2026-11-29-take-175-comments.md`:
   - C1 to C16, Post's section;
   - D1 to D8, the Report dialog;
   - A1 to A7, AdminComments;
   - L1 to L3, the link pages;
   - S1, server copy, and B1, sorting.
   - **Owner's calls:**
     - The board wins, except A6: keep the "on [Post title]" link.
     - US dates ("March 3, 2026") in the kit's `TimeAgo`, past four weeks and in every title (D8).
   - **Boards:** `Post`, `AdminComments`, `CommentsConfirm` and `CommentsUnsubscribe.dc.html` in VM Website's `design\site\`. Their generators are `build_pages.py` (`post()`, `link_page`) and `build_step3_admin.py` (`comments()`); the colour names are in `site_kit.py`.
   - **How:**
     - Draw the board's page look in comments' own CSS, its sizes at the board's values, as the kit's `.mf-site-look` does.
     - Colours by token: NIGHT is `field`/`canvas`, PANEL `surface`, BONE `text-strong`, SOFT `text`, MUTED `text-muted`, LINE/LINE2/LINE3 `border`/`border-strong`/`border-control`, FIRE `accent`, ONFIRE `on-accent`, CORAL `danger`.
     - The section is content-box: 760px of content, 40px padding, 20px at 600px and under.
     - `.mf-comments .mf-dialog` restyles the kit's Dialog, which sits inside the section.
   - **Tests:**
     - The CSS by an e2e spec of computed values, as `kernel/tests/e2e/admin-forms.spec.ts` measures, seen failing first.
     - Vitest for B1, L2, C14, C15 and D4; pytest for S1.
3. **media 0.2.0, videos:** contract §2 D, decision 0083, `media_0002`, which grants `media.video.*`. It requires `embeds ^0.1`. The owner sets the bucket's CORS (§2 A) before the first real upload.
4. **Then, in order:**
   - discography 0.1.6 (§2 F, `discography_0003`);
   - featured 0.2.1: the picker's uploads, kinds on items and `USES` (`featured_0003`);
   - media 0.2.1 (`useVideo`, §2 E);
   - discography's "Link it" through `roster.profile`.
5. **Close out** past ~400K tokens:
   - both lanes' prompts;
   - the side lane's Result folded into the handoff;
   - step 3 flipped to done once both board checks pass.

## 5. Ask the owner, don't decide

- Any change to the video contract beyond its "Changes after approval".
- Removing the `discography-0-1-0` worktree.

## 6. Environment and traps

- **Full Python suite:** about 45 minutes. Merge `main` first, then run it in the background: `$env:PYTHONUTF8 = "1"; $env:MECHFRAME_REQUIRE_DB = "1"; .venv\Scripts\python.exe -m pytest -q`. Don't edit files while it runs.
- **E2E:** `npm run build`, then `node node_modules/@playwright/test/cli.js test <spec> --workers=1`.
- **The Bash tool turns `\\` into `\` in heredocs.** Write patch scripts with the Write tool, and run them with `python -I <file>`.
- More traps: `docs/HANDOFF.md`, Notes.

## 7. IDs

- **Yours:** decisions 0083 to 0089; `media_0002`, `discography_0003`, `featured_0003`, `comments_0002`, `blog_0002`, `kernel_0018`.
- **The side lane's:** 0082 and 0077 to 0079; `featured_0002`, `kernel_0019`, `embeds_0001`.
- PR numbers come from GitHub just before each push.

## 8. Candidates for `knowledge/`

- A signed upload link can't be taken back. Land the browser's PUT on a ticket's own key, copy it to the served key, and check the copy (Codex on #178).
- Cloudflare R2 takes presigned PUT, GET, HEAD and DELETE, but not presigned POST form uploads.
