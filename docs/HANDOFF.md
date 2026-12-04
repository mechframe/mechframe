# Handoff

Overwritten every session. This one: 2026-12-04, Claude Code on the owner's machine, session M4x, the main lane (the owner away on Remote Control; one context compaction partway through).
- **Landed:** #219, shop 0.1.0 with the kernel's `events.listeners` (74d8f9c), the Marketplace's second PR. The side lane landed #218, community 0.1.2 (987d410), VM Website's board patch.
- **Open:** nothing.
- **`main`** holds #219 on top of #218. Progress is 85% (53 of 62). Step 5 (the Marketplace) is "next": shop's admin pages (0.1.1) and downloads are left. Step 4 (community) waits for VM Website's measures of 0.1.2.

## State

- **shop 0.1.0 (#219, decision 0087):** products and variants, the cart's quote, checkout, orders and shipping rates, to the contract's §2 B (`dev plans/contracts/marketplace.md`; its "Changes after approval" has shop's notes).
  - **Checkout** makes the order `pending`, holds stock and starts Stripe's checkout through `payments.public` in one transaction. The hold is a guarded `UPDATE` in id order under `lock_timeout '8s'`: the last one's second buyer waits, then gets 409 `shop.sold_out`; a wait past 8 s is 503 `shop.busy`.
  - **payments' three events** are each acted on once, in any order. Paid takes the stock, keeps Stripe's amounts and the buyer, mails the receipt, tells staff and emits `shop.order.paid`; lapsed gives the hold back; a full refund restocks what hadn't shipped and emits `shop.order.refunded`.
  - **The kernel's `events.listeners(name)`** (the owner's pick): Delivers offers only the types of modules that hear `shop.order.paid`, so shop imports none of them.
  - **Hooks:** lifecycle, taxonomy, search, hook 11's `USES` ("<product> in the shop", "Sold as <product>"), server copy, privacy, the Dashboard's `shop.to_ship` and two setup steps, and the site's `Options(path=)`.
  - **The web** is `public.ts` only: the reads, the cart (`useCart`, in the browser's storage), checkout and the buyer's orders. There are no admin pages yet, so `module.json` lists no admin routes; the rates and a first product go through the admin API (`MODULE.md`, Install notes).
  - **The review** (Codex, CodeRabbit), fixed in 1df0443 and 74d8f9c, each with a test seen failing first:
    - a sale or restock changes the product's version;
    - an order line keeps whether it held stock, and its key to its variant is RESTRICT, so a delete racing a checkout waits and is refused;
    - a refund asked holds shipping (`refund_asked_at`, 409 `shop.refund_underway`);
    - an erased buyer stays erased when a late payment is heard (`forgotten_at`);
    - the rates save takes an advisory lock;
    - `null` is refused except for `about` and `category`;
    - the restock stops at the limit; the CSV is CRLF; the cart keeps whole quantities;
    - a line keeps what its payment took (`taken`), and its refund gives back only that;
    - a limit set on a variant with none makes the checkouts under way hold (or is 422), and a checkout meeting one set as it starts holds then;
    - a checkout's lines go in inside its savepoint, so a variant deleted meanwhile is 409 `shop.sold_out`.
  - **CI's first run** failed on `USES`: its query on an untyped `jsonb_array_elements` column couldn't be built, and media's video page met it in e2e. The column is typed JSONB now, with `tests/backend/test_uses.py`.
  - **Tests:** 39 backend and contract, 10 Vitest, `module-contract-lint` clean. No e2e of shop's own yet: 0.1.1 brings it with the pages.
- **community 0.1.2 (#218), the side lane's:** VM Website's board patch, CM1 to CM6, CA1 to CA5 and canvas 149's signed-in states (CW1 to CW4). The overview gains `timed_out_until`. Channels' editor is a card beside the list, and the rows move by a grip. Its Result is in `dev plans/done/2026-12-04-side-lane-community-boards.md`.
- **Step 2b** has every PR in and waits for the owner's CORS and VM Website's measures.

## Next

1. **Main lane:** `dev plans/2026-12-04-next-session-m4y-shop-admin.md`: shop 0.1.1, Marketplace › Products, its editor and Orders, to VM Website's boards.
2. **Side lane:** `dev plans/2026-12-04-side-lane-downloads.md`: downloads 0.1.0 (§2 C), in a worktree.
3. **VM Website** takes shop only once 0.1.1 lands. It still has to measure community 0.1.2 at 390 and in each signed-in state.

## Open questions for the owner

- **A public `is_live` for modules** (a kernel contract change): community's socket can't read the kernel's idle and staff session lifetimes, which are private in `auth.sessions` (#214's description).
- **Guest erasure (#219), my call, for you to confirm:** erasure matches orders by account and address. A guest's checkout still pending at that moment has neither, so once paid it keeps the buyer's details for its receipt and shipping. The alternative is asking Stripe during erasure. It's in shop's `MODULE.md` Known limits.
- **Community's open items (from #218):** CM3's Artists aren't links, since nothing yet finds a person's page from their account. "Only the collective posts here." and the Badges hint's "the Artists" are Vibrant Mindz's words, drawn as they are in every theme.
- **Stripe:** test keys on staging, and the webhook endpoint in Stripe's dashboard (payments' `MODULE.md`), for a test order on staging.
- **The bucket's CORS at Cloudflare** (decision 0080), then a ~400 MB staging upload.
- **Clean-up:** removing the old worktrees (`discography-0-1-0`, `discography-single-from-file-2fee24`, `remote-control-standby-7caa13`, `roster-contract-owner-a7eeaa`, `featured-f5-f6-players-44be67`; each `node_modules` junction needs `cmd /c rmdir` first), and the ledger's old assets.
- **Wording:**
  - whether other modules' dates follow TimeAgo's US order;
  - whether a video's captions "Replace" becomes "Replace captions".

## Notes

- **IDs:**
  - **Main lane:** used decision 0087 and migration `shop_0001`. It has 0089, and `shop_0002`, `comments_0002`, `blog_0002`, `kernel_0018` and `media_0003`.
  - **Side lane:** has 0088, 0090 and 0079, and `downloads_0001`, `community_0002`, `discography_0004`, `embeds_0001` and `kernel_0020`.
- **Traps met:**
  - A sequence owned by its column reads to Alembic as a serial's default. Keep the model's `Sequence` as the column default, with no `server_default`, or `test_models_match_the_migrations` fails.
  - `table_valued("value")` on `jsonb_array_elements` gives an untyped column, and `["type"]` on it raises `NotImplementedError` when the query is built. Use `table_valued(column("value", JSONB))`.
  - When a module adds a `USES` pointer, run the tests of the modules that read `kernel.refs.uses` (media, featured, portfolio, discography). The targeted set alone missed it.
  - A Bash heredoc turned a typed `\r` into a real carriage return in a test file: build it with `chr(92)`.
  - `renderWithKernel`'s `rerender` drops the providers. Use a host component with state.
  - A real race test holds the row in one session, starts the second in an `asyncio` task, checks that it waits, then commits the first.
- **Still true:** no full local suite before a push. CI's full suite (about 20 minutes) gates landing, and Auto-fix doesn't wake on success.

## Warnings

- Nothing from VybeSite's `dev plans\` or `snapshots\`.
- Never edit `C:\DEV\VM Website`, never type a key for the owner, never create a third-party account, and never apply a site's `railway.ts`. CI's security gates are the owner's to edit.
- No suite calls Stripe. Its fake's keys are made-up strings split in two so no scanner reads them as real.
