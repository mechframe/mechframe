# Side lane (M18): discography 0.1.6, a single from a file (P1)

Start this in a **worktree** under `.claude/worktrees/`, on its own branch from `main` ("Two lanes" in `CLAUDE.md`), once M17's PRs (hook 12, featured 0.2.0) are on `main`. Read this file from the main checkout's `C:\DEV\AI-DevKit\dev plans\`, since the worktree's copy may be older. Follow it from section 4.

## 1. Your lane

You're the side lane (the project is in `CLAUDE.md`).
- The main lane does media 0.2.0's videos, then featured 0.2.1 and media 0.2.1, from `dev plans/contracts/video-and-players.md` (asks C, P1 and P2, approved 2026-11-29).
- You take the contract's PR 5, discography 0.1.6 (§2 F), the main lane's call (M4q), so the two run side by side.

## 2. Yours, and not yours

- **Yours:** `modules/discography` alone:
  - `POST /api/discography/admin/singles` (`discography.release.manage`, multipart `file`, `BODY_LIMITS` 64 MB) → 201 `FullTrack`: a draft release of kind `single`, it and its one track titled from the file's name without its extension, the master through `upload_track`'s checks and errors, with `publish_when_ready`;
  - `discography_0003_singles.py`: `discography_release.publish_when_ready`, boolean, not null, default false;
  - `process_track`: a release with `publish_when_ready` published once its stream file is made, the flag cleared; a failed stream file leaves it a draft, flagged as a failed upload is now;
  - the web: a `refs.upload` entry (hook 11, #179), "Upload a track" with the hint "WAV, AIFF, FLAC, Ogg or MP3, up to 60 MB each. Each one goes into Music as a single, named after its file.", into "Music", `multiple: true`, its `readiness` reading `GET /admin/tracks/{id}`: "A new single in Music. Making the stream file 64%: it's on the site once that's done.", then null once it's live.
- **Not yours:** media, featured (its picker draws your entry in the main lane's featured 0.2.1), comments, the kit, the kernel; `docs/HANDOFF.md`, `CLAUDE.md`'s state sections and the published ledger. Your PR still runs `python -m tools.progress` and adds its number to step 2b's `prs`.
- **Generated files:** after merging `main`, take main's copies and make them again (`docs/COMMANDS.md`).

## 3. State (verify it)

Checked 2026-11-29, about 20:10 Eastern (01:10 UTC on the 30th):
- **`main`:** d3d8d37 (#179, hook 11's uses and uploads, with the web slot `refs.upload` your entry fills).
- **Open:** your #183 (hook 12); your featured 0.2.0 on `feat/featured-named-players`; the main lane's #184 (comments 0.1.1, reactions 0.2.1) and its handoff's docs PR.
- **Built:** discography 0.1.5 (Bandcamp's player, #174); its migrations are `discography_0001` and `_0002`.
- **Progress:** step 2b (this contract) is "next". Your PR adds its number to its `prs`.

## 4. The job, in order

1. **Branch from `main`** once M17's PRs are on it; merge `main` again before you push.
2. **Tests first** (contract §7): a single from a file is a draft, published when its job finishes and not when it fails; the route's access (anonymous 401, member 403, editor allowed) and `upload_track`'s refusals; the title without the extension; the entry and its readiness in Vitest (a fake fetch), each seen failing first.
3. **Records:** discography's `CHANGELOG.md`, `MODULE.md` and contract (`dev plans/contracts/discography.md`); a decision record only if you settle something the video contract didn't (yours is 0085).
4. Run `tests/`, `kernel/tests/contract/` and discography's own suites, lint and types; CI's full suite gates the PR.
5. **Report** in the PR and in section 9. Tell VM Website's newest Dev session the PR number at the push and the landing.

## 5. Ask the owner, don't decide

- Anything the contract's §8 didn't settle.

## 6. Environment and traps

- **"Two lanes" in `CLAUDE.md`:** the worktree, its `node_modules` junction, one e2e run and one full suite at a time.
- **Write patch scripts with the Write tool** and run them with `python -I <file>`: the Bash tool turns a doubled backslash into one inside heredocs.
- **A version bump** makes `openapi.json`'s `info.version`, `docs/HOST-VARIABLES.md` and `catalog.json` stale: bump first, then `python -m tools.openapi`, `python -m tools.host_variables` and `mechframe catalog`.
- **Review bots:** cubic is out of quota until 18 December; ask Codex again with `@codex review`. Push the branch once, then fixes batched.

## 7. IDs

- **Yours:** decisions 0085 and 0077 to 0079; `discography_0003`, `kernel_0019`, `embeds_0001`.
- **The main lane's:** 0083, 0084 and 0086 to 0089; `media_0002`, `featured_0003`, `comments_0002`, `blog_0002`, `kernel_0018`.
- PR numbers come from GitHub just before each push.

## 9. Result

2026-11-30, the side lane (Dev 62, worktree `discography-single-from-file-2fee24`): **#187, discography 0.1.6**, on branch `claude/discography-single-from-file-2fee24`; it lands by fast-forward once CI's "CI result" is green on its head.

- **Built as §2 F says:** `POST /admin/singles` (a draft single and its one track named after the file without its extension, through `upload_track`'s checks, a refused file leaving no release); `discography_0003` (`publish_when_ready`), published with the stream file's commit, a failed one kept a draft until Try again; the web's `refs.upload` "Upload a track" (`web/singles.ts`).
- **Settled past §2 F**, in both contracts' change logs, no decision record: a person's publish, schedule or unpublish clears the flag first; the job's finish holds the release before the track; the upload goes by XMLHttpRequest for the picker's progress.
- **CodeRabbit on #187**, both fixed: a title is read from the whole file name before the kept name is cut to 150 (an untagged upload's too); `FullTrack` gains `release_status` and `publish_when_ready`, so the readiness row promises the site, or says "kept as a draft", only when that's so. Codex found nothing.
- **Tests:** discography 188 Python and 95 Vitest; `tests/` and `kernel/tests/contract/` 713 passed, 1 skipped, 19 xfailed (on the first commit).
- **For the main lane:** featured 0.2.1's picker draws the entry; its fake entry can follow `tests/web/singles.test.ts`. No board draws "Live when ready" on Albums or the album editor yet (MODULE.md's Known limits).
- **IDs:** used `discography_0003` only. Decisions 0078, 0079 and 0085, `kernel_0019` and `embeds_0001` stay free; 0077 was M17's.
- VM Website's Dev 34 was told #187 at its push.
