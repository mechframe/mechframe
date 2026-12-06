# Handoff

Overwritten every session. This one: 2026-12-05 to 06, Claude Code on the owner's machine, session M4y, the main lane (the owner away on Remote Control; one context compaction partway through).
- **Landed:** #222, shop 0.1.1 with the kernel's slot `shop.order.actions` (fbeba62), the Marketplace's third PR. The side lane landed #221, downloads 0.1.0 (99c0388), with the minimatch fix CI's audit needed, then #224, community 0.1.3 (d363cd6): VM Website's board patch of 0.1.2 (CM7 to CM21, CA9 to CA11; CM18 and CM20 kept as built), Codex's fix for Edit on a thread's root, and filelock 4.3.3 for pip-audit's CVEs.
- **Open:** nothing. The side lane takes downloads 0.1.1 next.
- **`main`** holds #224 on #222 on #221, then this docs PR (#223). Progress is 85% (53 of 62). Step 5 (the Marketplace) has every module in; VM Website takes shop next, and the v1.0 gate waits on community.

## State

- **shop 0.1.1 (#222, decision 0089):** Marketplace › Products, the product editor and Orders, drawn to VM Website's AdminProducts and AdminOrders boards (`dev plans/contracts/marketplace.md`; its "Changes after approval" has the 0.1.1 entry).
  - **Products:** search, the category chips, a cursor; rows say who handles each, ships, pre-order and stock.
  - **The editor** (no board; on the kit): words with a server preview (`POST /admin/preview`), pictures, category and tags through taxonomy, About and Delivers through `/admin/refs`, variants, the version on save with the kit's three-way merge, publish, unpublish, delete held by `shop.in_use`.
  - **Orders:** the note with Ship the oldest, five views with counts, the order beside the list at its own address, ship with tracking, refund before shipping (asked first), resend the receipt, Export. The shipping rates are folded under Orders.
  - **The slot** `shop.order.actions` (`OrderActionParts`, as `ShareParts`): downloads 0.1.0 has the part, "Resend download links"; a downloads 0.1.1 patch fills the slot.
  - **Answers gained** what the boards draw, shop's own: product rows' `stock`, `ships`, `preorder`, `handled_by`; order rows' `summary`, `ships`, `member`, `refund_asked`; `oldest_to_ship`; an order's `picture`.
  - **The review** (Codex, then CodeRabbit's 6), each fix with a test seen failing first and a mutant caught:
    - the tags box keeps typed words and shows tags a merge brings in;
    - the rates have a version, made from the same read as the rates: a save from an older read is 409 `shop.rates_changed` with the rates now, and the editor offers "Show theirs";
    - a refunded order that would have shipped says "Not shipped" (`ships` on a row);
    - an order opens without its picture while public storage is off;
    - a new product keeps what was typed while it was being made; a conflict resolved keeps what was typed while it was asked.
  - **Tests:** backend and contract (shop's suite), 22 Vitest, e2e (`shop.spec.ts`: made, published, bought on the fake's page, shipped, a second refunded, both themes with axe; `boards.spec.ts` at 1440, 960, 961 and 390).
  - **E2E projects:** shop's specs run after payments' (`marketplace` depends on `payments`, which disconnects Stripe to measure its board); `--no-deps` runs them alone.
- **downloads 0.1.0 (#221), the side lane's (decision 0088):** private files granted through hook 9 and downloaded by signed links, keys mailed once paid, revoked on refund. Its Result is in `dev plans/done/2026-12-04-side-lane-downloads.md`, with what it left:
  - hook 11: a delete and a new reference to the same thing can both commit (read, not locked), for media, featured and downloads alike: the kernel's `refs` to close;
  - the kernel's admin routes and nav entries name one permission; "any of" would let a role with only `downloads.access.manage` open Downloads;
  - `GET /mine` answers every purchase, not a cursor page as SPEC asks of lists.
- **Step 2b** waits for the owner's CORS and VM Website's measures. **Step 4** waits for VM Website's measures of community 0.1.3.

## Next

1. **Main lane:** `dev plans/2026-12-05-next-session-m4z-shop-take-and-gate.md`: VM Website's take of shop 0.1.1 (patches as 0.1.2), then the v1.0 gate's evidence for the owner (SPEC 19, decision 0005).
2. **Side lane:** `dev plans/2026-12-05-side-lane-community-dms.md`: downloads 0.1.1 (the slot filled), then community 0.2.0, direct messages, to its approved contract (`dev plans/contracts/community-dms.md`).
3. **VM Website** (Dev 42 is the newest) takes shop 0.1.1 now, and measures community 0.1.3.

## Open questions for the owner

- **The side lane's two kernel asks** (seam changes, so yours): `auth.user.verified` carrying the address it confirmed, and a way to read a listener's oldest queued job.
- **A public `is_live` for modules** (a kernel contract change): community's socket can't read the kernel's private session lifetimes (#214).
- **Guest erasure (#219), my call, for you to confirm:** a guest's checkout still pending at erasure keeps the buyer's details once paid. shop's `MODULE.md` Known limits.
- **Community's open items (#218):** CM3's Artists aren't links yet; two Vibrant Mindz phrases drawn in every theme.
- **Stripe:** test keys on staging and the webhook endpoint in Stripe's dashboard, for a test order there.
- **The bucket's CORS at Cloudflare** (decision 0080), then a ~400 MB staging upload.
- **Clean-up:** the old worktrees (each `node_modules` junction needs `cmd /c rmdir` first) and the ledger's old assets.
- **Wording:** other modules' dates in TimeAgo's US order; a video's captions "Replace" as "Replace captions".

## Notes

- **IDs:**
  - **Main lane:** used 0089. It has 0091 and 0093, and `shop_0002`, `comments_0002`, `blog_0002`, `kernel_0018` and `media_0003`.
  - **Side lane:** used 0088 and `downloads_0001`. It has 0079, 0090 and 0092, and `community_0002`, `discography_0004`, `embeds_0001`, `kernel_0020` and `downloads_0002`.
- **Traps met:**
  - React Router renders a navigation as a transition: a Vitest test that checks right after the address changes sees the old page. Let it land (`act` and a short wait).
  - TanStack Query tells its observers on a timer, and structural sharing copies a changed answer: a mutant that "should" fail can pass through a sync that runs anyway. Test the case that tells them apart.
  - Vitest is silent for passing tests: `--silent=false` shows `console.log`.
  - A tool parameter turns a typed `\n` inside a heredoc into a real line break: build it with `chr(92)` or avoid it.
- **Still true:** no full local suite before a push. CI's full suite (about 20 minutes) gates landing, and Auto-fix doesn't wake on success.

## Warnings

- Nothing from VybeSite's `dev plans\` or `snapshots\`.
- Never edit `C:\DEV\VM Website`, never type a key for the owner, never create a third-party account, and never apply a site's `railway.ts`. CI's security gates are the owner's to edit.
- No suite calls Stripe. Its fake's keys are made-up strings split in two so no scanner reads them as real.
