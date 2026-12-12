# 0102: The kernel counts dev builds, and a module requires the build it needs

- **Date:** 2026-12-11
- **Status:** Decided; applied with its PR. The owner chose this job ("Let's do all of them in order") and "Count dev builds", as recommended. The contract is `dev plans/contracts/kernel-dev-builds.md`.
- **Context:**
  - The kernel has been `0.1.0-dev.0` since K0, and every module requires `^0.1` (decision 0050). Nothing could tell one kernel from another.
  - So #240 (pins) and #242 (`anyOf`) could only write down that an older kernel breaks their modules. `jobs.oldest` and `kernel.session_live` (decisions 0100 and 0101) would fail outright on one.
  - A range's lower bound couldn't be a pre-release.
- **Decision:**
  1. **Until 1.0.0 the kernel is `0.1.0-dev.N`.** Each kernel contract change steps N in its own PR, in `kernel.json`, `version.py` and `version.ts`. This PR makes it `0.1.0-dev.1`: decisions 0092, 0097, 0079, 0098, 0100 and 0101.
  2. **A range's bound may be a whole version with a pre-release.** `^0.1.0-dev.1` is `>=0.1.0-dev.1 <0.2.0`; `~`, `>=`, `>`, `<=` and `<` follow precedence. Every range readable before reads the same.
  3. **A module that calls what a build added requires that build:** community 0.2.3, downloads 0.1.7, featured 0.2.4, media 0.2.6, shop 0.1.5 and the module template, at `^0.1.0-dev.1`.
  4. **`tests/test_kernel_requires.py` holds it:** `ADDED` lists each build's additions as patterns. A module whose code calls one must refuse the build before, and every module must take the current kernel. A kernel contract PR adds its build's row.
  5. **`mechframe check` compares each copied module's `requires.kernel` with the kernel the lock records,** by `add`'s own rule, and exits 1 when one isn't met. It compared versions only with the checkout's before, so a module copied in without `add` passed (Codex on #250).
- **Alternatives:**
  - **Minor bumps (0.2.0, 0.3.0).** Not taken (the owner): under 0.x a minor breaks, so every `^0.1` would refuse the new kernel and every manifest would change each time.
  - **Leaving it to the freeze (decision 0091).** Not taken (the owner): sites break meanwhile.
  - **A separate "kernel features" list in the manifest.** Not taken: a version is what `add` and the lock already hold.
- **Consequences:**
  - `mechframe add` refuses such a module on an older kernel, and `check` fails a site that holds one, both with "needs the kernel ^0.1.0-dev.1": the fix is `mechframe upgrade kernel`. A site's CI runs `check`, so it fails there too.
  - Each later kernel contract PR steps the build and adds its `ADDED` row if modules may call what it adds.
  - At 1.0.0 the kernel becomes `1.0.0`, every module `^1.0`, and these bounds go (decision 0091).
- **See:** `dev plans/contracts/kernel-dev-builds.md`; decisions 0050, 0053, 0092, 0097, 0100 and 0101.
