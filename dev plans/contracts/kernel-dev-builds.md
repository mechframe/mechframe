---
feature: "The kernel counts dev builds, and a module requires the build it needs (decision 0102)"
status: approved
approved: 2026-12-11, the owner ("Let's do all of them in order"; "Count dev builds", as recommended)
plan: `dev plans/done/2026-12-11-side-lane-m29-anyof-landing.md`, section 4's fourth job (the #240 and #242 Results' "a module can't require a kernel version")
pr: — (read from GitHub just before the push)
---

# Contract: the kernel counts dev builds

## 1. Goal

`mechframe add` and `mechframe check` refuse a module on a kernel too old for it, instead of letting it fail without a word. The kernel has been `0.1.0-dev.0` since K0, and every module requires `^0.1`, so nothing can tell one build from another. A site that adds downloads 0.1.4 to an older kernel gets a Downloads page shut to everyone (#242). shop 0.1.4 on an older kernel calls `refs.find(pin=True)`, which that kernel doesn't take (#240). Parts 2 and 3 of this lane add `jobs.oldest` and `kernel.session_live`, which an older kernel doesn't have at all.

## 2. Interfaces

- **The kernel's version** until 1.0.0 is `0.1.0-dev.N`. Each kernel contract change steps N in its own PR: `kernel/kernel.json`, `kernel/backend/kernel/version.py` and `kernel/web/src/version.ts`, which tests already hold equal. This PR makes it `0.1.0-dev.1`. That build holds decisions 0092 (refs pins), 0097 (`anyOf`), 0079 (`auth.user.verified` v2), 0100 (`jobs.oldest`) and 0101 (`session_live`).
- **Ranges** (`cli/mechframe/ranges.py`): a bound may be a whole version with a pre-release.
  - `^0.1.0-dev.1` is `>=0.1.0-dev.1 <0.2.0`, and `~1.2.4-rc.1` is `>=1.2.4-rc.1 <1.3.0`.
  - `>=`, `>`, `<=` and `<` compare with such a bound by precedence.
  - Every range that was readable before reads the same, so `^0.1` still takes every dev build.
- **`mechframe check`** names each copied module whose `requires.kernel` the lock's kernel doesn't meet, and exits 1 (`kernel_unmet` in `--json`). A range it can't read is a manifest that doesn't validate: exit 2.
- **A module that calls what a build added** requires `^0.1.0-dev.N`. This PR makes these require `^0.1.0-dev.1`, each with a patch bump:
  - community 0.2.3 (`session_live`);
  - downloads 0.1.7 (pins, `anyOf`, `jobs.oldest`);
  - featured 0.2.4 and shop 0.1.5 (pins);
  - media 0.2.6 (`deleting=True`);
  - and `modules/_template`, whose code shows pins.
- **The guard** (`tests/test_kernel_requires.py`): `ADDED` names each build's additions as patterns in a module's own code. A module whose code matches must refuse the build before. Every module must take the current kernel. A kernel contract PR adds its build's row.

## 3. Data

None. The lock file already records the kernel's version (SPEC 13). `mechframe upgrade kernel` writes the new one.

## 4. Files

- `kernel/kernel.json`, `kernel/backend/kernel/version.py`, `kernel/web/src/version.ts` and `kernel/openapi.json` (generated);
- `cli/mechframe/ranges.py` and `check.py`, with `cli/tests/test_ranges.py`, `test_check.py`, `test_add_remove.py` and `test_catalog.py`; `cli/README.md`;
- `tests/test_kernel_requires.py` (new);
- the five modules' `module.json`, `CHANGELOG.md` and `openapi.json` (the version only), downloads' `MODULE.md`, and `modules/_template/module.json`;
- SPEC 12 (`check`), 13 and the change log; decision 0102;
- the generated `catalog.json` and `docs/HOST-VARIABLES.md`.

## 5. Conventions this follows

SPEC 5 and 13 (semver; the lock file); decisions 0050 (ranges, `add`) and 0053 (`upgrade kernel`).

## 6. Non-goals

- **Minor bumps per change.** Not taken (the owner): under 0.x a minor breaks, so every `^0.1` would refuse the new kernel.
- **Setting the 1.0.0 policy.** That's the freeze's (decision 0091). At release the kernel becomes `1.0.0`, every module requires `^1.0`, and these bounds go.
- **Upgrading installed modules.** There's no `mechframe upgrade <module>` yet. `check` fails a site whose kernel an installed module's range doesn't take; it upgrades nothing.

## 7. Acceptance

1. Each new range case holds, and every old one still does (`test_ranges`, seen failing first).
2. `add` refuses a module that needs `^0.1.0-dev.2` on a `0.1.0-dev.1` site.
3. The guard fails on today's manifests (seen: `_template`, community, downloads, featured, media and shop), and passes once they require `^0.1.0-dev.1`.
4. Every module takes the kernel `0.1.0-dev.1`.
5. `check` exits 1 on a site whose lock says `0.1.0-dev.0` and that holds a module needing `^0.1.0-dev.1` (seen passing with exit 0 first; Codex on #250).

## 8. Open questions

None: the owner chose dev builds.
