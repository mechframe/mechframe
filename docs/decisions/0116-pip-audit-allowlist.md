# 0116: pip-audit may pass an advisory nobody has fixed yet, for a while

- **Date:** 2026-12-22
- **Status:** Decided; applied with its PR. The owner chose it ("Allow the exception") over waiting for Pillow 13.1, as recommended. It amends decision 0015, whose allowlist covers npm only.
- **Context:**
  - CI's pip-audit step failed on any known vulnerability, with no way to accept one.
  - CVE-2026-137940 (GHSA-rr9w-vmjp-9cg9, medium) was published on 2026-12-22. It affects every Pillow release, 13.0.0 included: dividing by -1, or taking the remainder, with `ImageMath` on a crafted TIFF's 32-bit pixels crashes the process.
  - No upgrade clears it. The fix is merged upstream, and 13.1.0 is planned for 2027-01-02. Until then every pull request that touches code would stay red.
  - Nothing in MechFrame uses `ImageMath`, and media opens only PNG, JPEG and WebP.
- **Decision:**
  1. **CI runs `python -m tools.pip_audit`.** It runs the same pip-audit over both requirements files, and passes only the advisories listed in `tools/pip_audit_allow.json`, each for its own package.
  2. **An advisory may be listed only when** no release fixes it, the flaw is in a part of the package nothing here uses, and the owner says yes to that one. The pull request says so.
  3. **An entry stops working when** a release fixes the advisory, a newer release of the package is out, its `until` date passes (90 days at most), pip-audit no longer reports it, or our code names the part it lists in `unused`. A test looks for that name too, so it fails before the audit, which runs last.
  4. **An audit that doesn't finish fails.** So does one that skips a package.
  5. **The first entry is Pillow's,** until 2027-01-15.
- **Alternatives:**
  - **Waiting for Pillow 13.1.** Not taken (the owner): no code could land for about 11 days, or longer if the release slips.
  - **pip-audit's own `--ignore-vuln`.** Rejected: it has no end date and no reason, and it stays after the fix ships.
  - **npm's rule, build and test tools only.** It doesn't fit: Pillow runs in production. The unused part takes its place, and the check looks for it.
- **Consequences:**
  - CI goes red the day a newer Pillow is out, on purpose: raise the floor in `requirements.in`, compile the pins again and remove the entry.
  - The search covers MechFrame's own code, not its dependencies'. For this entry they were checked by hand: no pinned package needs Pillow.
  - A site takes these pins, Pillow included, and its template's CI runs plain pip-audit, which this list doesn't cover. That job stays red there until 13.1, or until the site's owner decides.
- **See:** `tools/pip_audit.py`; `tests/test_pip_audit.py`; SPEC.md 15 and 16; decision 0015.
