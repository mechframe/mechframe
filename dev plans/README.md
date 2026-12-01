# dev plans

Session prompts and working plans, the owner's convention across `C:\DEV`. Each session ends with two starting prompts saved here (`CLAUDE.md`, "Two lanes", since 2026-11-22): `<date>-next-session-<topic>.md` for the main lane and `<date>-side-lane-<topic>.md` for the side lane, in a worktree. When a prompt's session is done, it moves to `done/`, so the ones left here are the jobs. Durable decisions go in `docs/decisions/`, not here.

Step 3's four modules are built and VM Website's checks pass but for comments' E2 and E3 (comments 0.1.2, #190, landed). Step 2b is `contracts/video-and-players.md` (asks C, P1 and P2): #178, #179, #183, #186, #187 and #188 (media 0.2.0's videos) landed. M4r's and M18's prompts are in `done/`. The main lane's job now is `2026-11-30-next-session-m4s-featured-picker.md`: featured 0.2.1 (the picker's uploads, with VM Website's Players F1, F2 and F4), media 0.2.1 and the e2e bucket. The side lane works from `2026-11-30-side-lane-m19-link-it.md` in a worktree: discography's "Link it", contract first.

`progress-ledger/` is the source of the visual progress ledger, https://claude.ai/artifact/48auLkb7Ajmyn2SNAni9rm: its page (`index.html`) and the rows `python -m tools.progress` makes from `docs/progress.json` (`rows.json`); its README says how to republish it.

`2026-11-17-k3-gate-evidence.md` is the evidence K3's gate was checked on: each service's tests and coverage, the two named tests, and the kernel's contract lint (#75).

`2026-11-19-k45-screens/` holds the sign-in and account screens beside their boards, at 1440 and 390 px in both themes, with what differs and why (#83).

`2026-11-19-k46-admin/` holds the admin's Dashboard and Activity beside their boards (and the boards as drawn), at 1440 and 390 px in both themes, with what differs and why (#84).

`2026-11-19-k47-people-roles/` holds the admin's People and Roles beside their boards (and the boards as drawn), at 1440 and 390 px in both themes, with both dialogs, and what differs and why (#85).

`2026-11-19-k48-settings-system/` holds the admin's Settings tabs (Site, Features, System) at 1440 and 390 px in both themes, with failed jobs on System, and `README.md` saying what differs from `AdminSettings.dc.html` and why (#87).

`2026-11-20-k4-gate-evidence.md` is the evidence K4's gate was checked on (contract §7): the runs, each bullet's tests, the one finding (a stale People list after a save under load, fixed by #89), and the kernel's contract lint (#90).

`2026-11-21-vibrant-mindz-push-plan.md` is the road from hook 4 to Vibrant Mindz's step 1, with the site's front end built alongside in its own session (the owner's decisions of 2026-11-21).

`2026-11-20-k5-gate-evidence.md` is the evidence K5's gate was checked on (contract §7): the smoke's runs, alone and with the fixture modules, each bullet's tests, and the kernel's close (KICKOFF): SPEC 16's rows in CI, the scans, one gap for the first module, and the spec sections changed since K0 (#96).

`contracts/` holds the one-page contract each feature that touches a seam gets before its code (`C:\DEV\knowledge\decisions\0008-feature-contracts.md`):

| File | What |
| --- | --- |
| `contracts/k3-storage.md` | K3's storage service, `kernel.storage` (PR #58) |
| `contracts/k3-email.md` | K3's email service: `email.send`, templates, SMTP and Resend (PR #59) |
| `contracts/kernel-auth-templates.md` | K2's auth mails on `kernel.*` templates (PR #60) |
| `contracts/k3-jobs.md` | K3's jobs: the queue, the worker and the scheduler, `kernel.jobs` (PR #63) |
| `contracts/k3-events.md` | K3's events: `events.emit`, listeners delivered as jobs, dead letters, `kernel.events` (PR #65) |
| `contracts/k3-audit.md` | K3's audit log: `audit.record` for every module, the staff and own-activity reads, pruning, `kernel.audit` (PR #67) |
| `contracts/k3-notifications.md` | K3's notifications: `notifications.notify`, per-person preferences per key, one-click unsubscribe, `kernel.notifications` (PR #69 predicted) |
| `contracts/k3-moderation.md` | K3's moderation: reports, the staff queue, word and link filters, actions and suspension, `kernel.moderation` (PR #71) |
| `contracts/k3-public-rendering.md` | K3's public rendering: each page's head, words and JSON-LD in the shell, real 404s, `sitemap.xml`, `robots.txt`, `llms.txt`, `kernel.server_copy` (PR #73) |
| `contracts/k4-web-kernel.md` | K4's web kernel: the typed client, the app shell, session, guards, slots, themes, the UI kit, the auth and account screens and the admin shell (with role editing and System), in eight PRs from #78 |
| `contracts/k5-cli-and-site-template.md` | K5's CLI and site template: `mechframe new`, `add`, `remove`, `check`, `catalog` and `create-owner`, the lock file, `templates/site/` from the harness, the start command; approved 2026-11-20, five PRs from #91 |
| `contracts/site-frame.md` | The site's own header and footer (`defineSite({ header, footer })`, `SiteAccountLinks`) and pages that run full bleed (`bleed: true`), VM Website's item 5; approved 2026-11-21 as recommended (PR #106) |
| `contracts/media.md` | The media module: the library every module picks images from (images only, the public bucket, "Used in" with Delete waiting); approved 2026-11-21 as recommended |
| `contracts/after-footer.md` | A page's part after the site frame's footer (`<AfterFooter>`), VM Website's item 6: the owner's goal, the agent's interfaces (PR #113) |
| `contracts/pages.md` | The pages module: Markdown pages, their addresses and moves, the header's and footer's menus through link slots a module loads (decision 0056); approved 2026-11-21 with the owner's four answers (the kernel's editor in #118, the module in #121) |
| `contracts/blog.md` | The blog module: posts, the kernel's AI writing help, generated covers and social posting, in four PRs; approved 2026-11-22 for the first (#123, with decision 0057), §8 saying what's still to ask and §9 what changed as it was built |
| `contracts/contact.md` | The contact module: the `/contact` form and the admin's Inbox, held messages set apart as spam, a notice to the Inbox's readers (decision 0059's `notify_holders`) and a newsletter sign-up for `campaigns`; approved 2026-11-22 as recommended |
| `contracts/campaigns.md` | The campaigns module: the newsletter and release announcements, double opt-in sign-ups, sends at a pace, bounces read back by IMAP and Resend's webhook, and `email.queue_message` made public (decision 0062); approved 2026-11-22, built in #134 |
| `contracts/kernel-ai.md` | The kernel's AI writing help, `kernel.ai` (decision 0058): `ai.client(db)`, the key as a host variable or saved in Settings → AI, Settings → Writing's rules and styles, and the editor's Write with AI through `editor.tools`; blog 0.1.2 takes it; approved 2026-11-23 as recommended, built in #135 |
| `contracts/embeds.md` | The embeds module: players from a pasted link behind a consent facade, the editor's Embed button and the YouTube playlist player, through two new kit slots, `editor.tools` (which the AI's buttons use too) and `prose.embed` (decision 0060); approved 2026-11-22 as recommended |
| `contracts/mechframe-upgrade.md` | M3's `mechframe upgrade kernel`: a site takes the kernel's changes from a Git ref, three ways against its lock, whole or not at all, with diffs for an agent where both sides changed; approved 2026-11-21 as recommended, built in #111 (decision 0053) |
| `contracts/hooks.md` | Decision 0018's ten contract hooks (decision 0052): content lifecycle, taxonomy, search index, seed data, bot check, consent, export and erase, dashboard cards, entitlements and profile tabs; one PR each from #97; draft, waiting for the owner |
| `contracts/account-name.md` | The account's name (decision 0061): a person sets it on a Profile page, staff set it in People if they outrank the person, `auth.name_changed` in the audit log, People's search finds names; no migration; approved 2026-11-23 as recommended |
| `contracts/discography.md` | The discography module (step 2's first): releases with a kind, tracks from an upload (soundfile makes the MP3 stream and peaks in a job, decision 0070) or a SoundCloud link, credits, streaming links, `MusicAlbum` and `MusicRecording` JSON-LD, and `public.py`'s `track_cards` and `release_cards` for `audio-player` and `featured`; approved 2026-11-24 as recommended |
| `contracts/discography-link-it.md` | discography 0.1.8's "Link it" (the side lane's M19): a credited name linked to a roster member through item references, so release and track credits link to the member's page, with no migration and no kernel change; **a draft for the owner**, six questions in §8 |
| `contracts/audio-player.md` | The audio-player module (step 2's second): one player for the site's own audio, inline bars and a docked bar, a queue, waveforms, one thing at a time with YouTube's playlist player, SoundCloud behind the same controls, and plays counted once per listener a day with no personal data kept; discography 0.1.1 takes it (decision 0071, #151); approved 2026-11-24 as recommended |
| `contracts/featured.md` | The featured module (step 2's third): slots of an ordered, schedulable list of another module's items or YouTube links, Admin › Homepage › Players, the Dashboard's "Now in the spotlight"; a new hook, item references, so featured needs no module's code (decisions 0072 and 0073); then discography 0.1.2 fills it; approved 2026-11-25 as recommended |
| `contracts/signed-out-session.md` | The signed-out session read (decision 0063): `GET /api/auth/session` answers 200 `{"user": null}` to a signed-out visitor, public and no-store, so a public page logs no 401; the contract suite reads "ended" through `Api.who()`; the template's smoke allows no 401. Approved 2026-11-23, as recommended |
| `contracts/ai-model.md` | The AI's model (decision 0064): Settings → AI's dropdown of Anthropic's newest Opus, Sonnet and Haiku, read each time; a saved model wins over `ANTHROPIC_MODEL`, saved only through its own route (settings' `own_route`); its own list budget. Approved 2026-11-24 as recommended, built in #144 |
| `contracts/blog-covers.md` | Generated covers (decision 0065): Draw a cover in the post editor, Claude's SVG cleaned by `kernel.svg` and kept as a PNG in the media library (blog 0.1.4, #147). Approved 2026-11-24 |
| `contracts/footer-shift.md` | The footer's first-load shift (decision 0066): the site frame draws nothing after an empty `<main>`, so the page and the footer arrive together. Approved 2026-11-24 |
| `contracts/social.md` | Social posting (decision 0067): the `social` module, any module's published item shared to the site's channels through Buffer, from a Share card the kernel's `content.share` slot carries; the token on the host or saved in Settings. Approved 2026-11-24 as recommended, built in #152 |
| `contracts/reactions.md` | The reactions module (decision 0068; step 3's first): Fire, Love and Mind blown under any module's live thing, named through item references and drawn by the kernel's new `content.reactions` slot, blog's posts first (blog 0.1.8). Approved 2026-11-28 as recommended, built in #170 |
| `contracts/portfolio.md` | The portfolio module (step 3, the side lane's M14): pieces by discipline, each with one picture from media, the account it's credited to, a year, words and an optional YouTube link; the Art page with a page per piece (`VisualArtwork`); `portfolio.piece.add` for an artist's own pieces and `portfolio.piece.manage` for every piece (decision 0074); approved 2026-11-28 as recommended |
| `contracts/comments.md` | The comments module (decision 0069; step 3's third): approved comments under any module's live thing, Top or Newest, one level of replies, a guest's and anyone's first waiting on Admin › Community › Comments to approve, reactions' heart on each, reports to the kernel's queue, replies mailed; blog's posts first (blog 0.1.9). Approved 2026-11-28 as recommended |
| `contracts/bandcamp-player.md` | VM Website's ask B (the side lane's M15): a track with no upload or SoundCloud link plays in Bandcamp's own player, its own or its album's, pasted as Bandcamp's embed code (discography 0.1.5, migration `discography_0002`); embeds 0.1.2's `EmbedFrame`, the frame alone behind a page's own Listen (decision 0075). Approved 2026-11-28 as recommended |
| `contracts/roster.md` | The roster module (step 3's last, the side lane's M16): a page per member, hidden until shown, in staff's order, with a photo from media, a line, disciplines (the Collective page's filter), a bio, a badge, links and their work picked through item references, in tabs the settings name; `roster.profile.edit` for a member's own page and `roster.profile.manage` for every profile (decision 0076). Approved 2026-11-29 as recommended, the disciplines kept |
| `contracts/video-and-players.md` | VM Website's asks C, P1 and P2 in one (the main lane's M4p): uploaded video in Media straight to the bucket (`kernel.uploads`, amending decision 0054), played by media's `useVideo`; Players' Upload a track making a single that's live once its stream file is made; the site naming its own players through the kernel's site options; hook 11's uses and uploads. Approved 2026-11-29 as recommended |

`npm-audit-allowlist/`: the proposal for `npm audit` with an expiring allowlist, adopted 2026-11-17 (#75, decision 0015). The tool, its list and its tests now live in `tools/` and `tests/`; the README stays as the record of why.
