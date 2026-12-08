# Handoff

Overwritten every session. This one: 2026-12-07, Claude Code on the owner's machine, session M5a, the main lane (one context compaction partway through).
- **Landed:** #232, a site leaving a module's account card off (f6e8411, decision 0093, VM Website's DA9); #231, downloads 0.1.2, VM Website's board check of 0.1.1 (d639173), on VM Website's word after its measure. The side lane: community 0.2.0, direct messages, with the gate's three community rows, is open (#233, c02d565), landing on green once it merges `main` (the owner lifted VM Website's hold).
- **Approved by the owner:** K2 step 9's contract, outside sign-in (`dev plans/contracts/k2-oauth.md`), and the v1.0 gate's answers (the evidence's "The owner's answers").
- **`main`** holds #231 (d639173) on #232 (f6e8411) on the last docs PR (#230), then this docs PR. Progress is 85% (53 of 62).

## State

- **downloads 0.1.2 (#231):** Marketplace › Downloads drawn as VM Website's AdminDownloads board, DA1 to DA8 (the used-up warning with Allow more in it, drawn in the kit's attention classes since the kit's `Attention` takes only a link; the table flush in its card; 63px rows; the customer's two lines; the used-up count in the danger tone; Private files and Rules side by side, stacking at 960), then DA14 from VM Website's measure of the PR (the cards' headings in the font's own line). Measured in `boards.spec.ts` at 1440 and 390, both themes, axe. Codex's double Allow more (one request at a time per purchase) and CodeRabbit's long file names, each tested first. `GET /mine` keeps no cursor, a Known limit.
- **DA9, the kernel's (#232, decision 0093):** `defineSite({ leaveOff: { "account.section": ["downloads"] } })` drops a module's account card where the kernel puts the site and modules together (`withSite`), warning when the module draws none. SPEC 8. VM Website checks the Account page when it takes the kernel.
- **The v1.0 gate** (`dev plans/2026-12-06-v1-gate-evidence.md`, the owner's answers 2026-12-07): K2's contract tests for steps 9 to 11 stay expected failures at v1.0; a Stripe test order on staging comes before the site's launch, not the freeze; community's three gaps went into 0.2.0 (#233); SPEC 16's Docs row now names CI's `tools.validate_schemas` (decision 0094, this docs PR), which settles the `mechframe check` question. **The freeze (decision 0091) is still the owner's word.**
- **K2 step 9, outside sign-in:** contract approved (Google first, then Apple, Microsoft, GitHub and Discord one small PR each; keys in admin Settings, host variables the fallback; VM Website draws the sign-in buttons and the Connected accounts card first, noted on its side for a later session). Nothing built. Authlib isn't in `requirements*.txt` yet.
- **The side lane:** community 0.2.0, direct messages, with the gate's three community rows (#233). DM2 (an @mention opening the member's card) is proposed as 0.2.1.
- **Step 2b** waits for the owner's CORS and VM Website's measures.

## Next

1. **Main lane:** `dev plans/2026-12-07-next-session-m5b-k2-oauth.md`: K2 step 9's backend from its contract, test-first from the 11 OAuth contract cases; the web once VM Website's boards are in.
2. **Side lane:** `dev plans/2026-12-07-side-lane-community-021.md`: community 0.2.1 (DM2, VM Website's measure of 0.2.0, CM3's Artist links).
3. **VM Website** takes downloads 0.1.2 and community 0.2.0, and draws K2's sign-in boards.

## Open questions for the owner

- **The freeze** (decision 0091 and SPEC's change log), on your word.
- **K2's steps 10 and 11** (decision 0029): 11 before the site's launch, contract after step 9's; step 10's invites (roster's "Invite an artist" waits on them) were due before the site's step 4: still wanted, and when? Its API keys come after.
- **The side lane's two kernel asks:** `auth.user.verified` carrying the address it confirmed, and a way to read a listener's oldest queued job. **A public `is_live`** for modules (#214).
- **Two kernel contracts from downloads 0.1.0 (#221):** hook 11's delete racing a new reference (read, not locked); admin routes and nav naming one permission ("any of" would let a role with only `downloads.access.manage` open Downloads).
- **Guest erasure (#219), to confirm:** a guest's checkout pending at erasure keeps the buyer's details once paid.
- **Stripe:** test keys on staging and the webhook in Stripe's dashboard, before the launch. **The bucket's CORS at Cloudflare** (decision 0080), then a ~400 MB staging upload.
- **Clean-up:** old worktrees (`cmd /c rmdir` each `node_modules` junction first) and the ledger's old assets.
- **Wording:** other modules' dates in TimeAgo's US order; a video's captions "Replace" as "Replace captions"; two Vibrant Mindz phrases drawn in every theme (#218).

## Notes

- **IDs:**
  - **Main lane:** used 0093 and 0094. It has 0091 (the freeze's), 0095 (step 9's record) and 0096; `kernel_0018` (the OAuth state), `kernel_0021`, `shop_0002`, `comments_0002`, `blog_0002`, `media_0003`, `downloads_0002`.
  - **Side lane:** used `community_0002` (#233). It has 0079, 0092 and 0097; `community_0003`, `discography_0004`, `embeds_0001`, `kernel_0020`.
- **Traps met:**
  - Edit `docs/progress.json` as text: `json.dump` reflows its one-line items into 1,200 changed lines.
  - A collapsed table's rows are measured by pitch: each row holds half its borders, so heights read 62.5 against 63.
  - A text element's box is its column's width: measure overflow by the text's range rects.
  - A heading's height against the board: measure it against a probe of the same words in the same font, `line-height: normal`; the harness has no Geist, so a fixed number lies.
  - CodeRabbit was rate-limited on #232; Codex's summary carries `has_any_findings` for the head.
- **Still true:** no full local suite before a push; CI's full suite gates landing, and Auto-fix doesn't wake on success.

## Warnings

- Nothing from VybeSite's `dev plans\` or `snapshots\`.
- Never edit `C:\DEV\VM Website`, never type a key for the owner, never create a third-party account (Google Cloud's OAuth app is the owner's), and never apply a site's `railway.ts`. CI's security gates are the owner's to edit.
- No suite calls Stripe or a real OAuth provider: the harness's fakes.
