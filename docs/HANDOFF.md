# Handoff

Overwritten every session. This one: 2026-12-02, about 21:40 to 23:55 Eastern, Claude Code on the owner's machine, session M4v, the main lane.
- **Landed:** #207, the two contracts (35936eb): V1's, Replace for a video (`dev plans/contracts/video-replace.md`), and step 5's, the Marketplace (`dev plans/contracts/marketplace.md`), approved by the owner "as recommended". #209, media 0.2.4 (V1 and V6; c149f1a), after the bots' one finding was fixed. The side lane landed #208 (featured 0.2.2, VM Website's F5 and F6; e38a439) and is free.
- **Open:** only this handoff's docs PR, which lands by `CLAUDE.md`'s rule.
- **`main`** was c149f1a (#209) when this was written. Progress is 85% (53 of 62); step 5 (the Marketplace) is "next", its contract done.

## State

- **media 0.2.4 (#209):** Replace in a video's panel (`media.video.manage`): a new file under the same id, its title, poster choice, captions and uses kept. It goes up through a ticket under the video's own key (`POST /admin/videos/{id}/uploads`, `PUT /admin/videos/{id}/file`, and its own cancel, `DELETE /admin/videos/{id}/uploads/{upload_id}`, since a route takes one permission). The old files go a day later by the new job `media.delete_files` (`jobs.py`). A draft in the panel moves to the new version only when the replace was the one change since. V6: the length chip sits on the well colour. Tests first (contract, service, Vitest, one themed e2e), mutants caught, `module-contract-lint` clean. The bots' one finding is fixed (c149f1a): a replace cancelled while its ticket was asked for, ending after the next had started, cleared that one's row.
- **The Marketplace's contract** (decision numbers 0086 payments, 0087 shop): hosted Stripe Checkout, keys pasted and sealed, signed webhooks (300 s window, each event once, one transaction), refunds; shop holds stock and starts the checkout in one transaction; downloads is hook 9's first user. Its "Changes after approval" holds two fixes from CodeRabbit.
- **Community's build** (the side lane's next job) can do its backend now; its new screens wait for VM Website's drawings (none in `C:\DEV\VM Website\dev plans\` at the close, read only).
- **Step 2b** has every PR in and waits for the owner's CORS and VM Website's measures.

## Next

1. **Main lane:** `dev plans/2026-12-02-next-session-m4w-payments.md`: land what's open, then payments 0.1.0 (the `stripe` package re-pinned with hashes, `harness/stripe_fake.py`, decision 0086), then shop, then downloads.
2. **Side lane:** `dev plans/2026-12-02-side-lane-community-build.md` (community 0.1.0, in a worktree).

## Open questions for the owner

- **The bucket's CORS at Cloudflare** (decision 0080), then a ~400 MB staging upload; **Stripe test keys** on staging once payments lands.
- **Removing the old worktrees** `discography-0-1-0`, `discography-single-from-file-2fee24`, `remote-control-standby-7caa13`, `roster-contract-owner-a7eeaa` and the side lane's finished `featured-f5-f6-players-44be67` (each `node_modules` junction needs `cmd /c rmdir` first), and **the ledger's old assets** (the classifier refuses the delete).
- **Dates:** whether other modules' dates follow TimeAgo's US order.
- **Two "Replace" buttons** in a video's panel when it has captions (the captions row's and the file's): whether the captions one becomes "Replace captions".

## Notes

- **IDs:** none used by the main lane this session. **The main lane has** decisions 0086 to 0089; migrations `payments_0001`, `shop_0001`, `downloads_0001`, `comments_0002`, `blog_0002`, `kernel_0018`, `media_0003`. **The side lane has** 0085, 0079; `community_0001`, `discography_0004`, `embeds_0001`, `kernel_0020`.
- **Traps met:**
  - Auto-fix events say not to switch branches: #207's fixes went in through a temporary worktree in the scratchpad, removed after.
  - Local Playwright with eight workers each recording video missed an image upload's 5 s toast: run with `--workers=2`.
  - The Vitest fetch stub can't `formData()` a form holding jsdom's File: read the raw body and match `; name="..."`.
  - A typed `\d` in a tool's string parameter lost its backslash in an e2e regex: build escapes with `chr(92)`.
  - Two kernel auth contract tests (a timing comparison, a sign-up's mail) fail under load and pass alone.
- **Still true:** no full local suite before a push; CI's full suite (about 20 minutes) gates landing and Auto-fix doesn't wake on success: ask the owner for "land it".

## Warnings

- Nothing from VybeSite's `dev plans\` or `snapshots\`.
- Never edit `C:\DEV\VM Website`, never type a key for the owner, never create a third-party account, and never apply a site's `railway.ts`. CI's security gates are the owner's to edit.
