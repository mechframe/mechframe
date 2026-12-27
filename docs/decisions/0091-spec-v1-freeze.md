# 0091: The spec is frozen as v1.0

- **Date:** 2026-12-27
- **Status:** Decided; applied with its PR. The owner's answers, each as recommended: "Yes, freeze now", "Keep dev builds until launch" and "A small step".
- **Context:**
  - SPEC 19 and decision 0005: v1.0 is frozen once blog, chat (`community`) and payments are extracted against the spec and pass SPEC 16's quality gate.
  - On 2026-12-06 two rows weren't checked in CI, and five smaller gaps were open. All are closed (#227, #233), and every row passes on today's code (`dev plans/2026-12-06-v1-gate-evidence.md`, "Run again").
  - Decision 0102 left the kernel's 1.0.0 to this one.
- **Decision:**
  1. **SPEC.md is v1.0,** and so is `kernel.json`'s `spec`, which the catalog takes, and a site's lock from its next take of the kernel. A test holds the number equal in all of them.
  2. **What frozen means:** a change to SPEC that breaks what a site or a module was built on is a new major version (2.0), and one that only adds is a new minor (1.1), stepped in the PR that makes it. Clearer words alone step nothing. Each still takes a decision record and a change-log line.
  3. **blog 0.1.13, community 0.4.5 and payments 0.1.8 are `stable`.** Only their status and version change. Every other module stays `experimental` until its own rows are checked.
  4. **The kernel stays `0.1.0-dev.N` until the first site's launch.** Then it becomes `1.0.0`, and every module requires `^1.0`.
  5. **K2's three API-key contract tests stay strict expected failures** (the owner, 2026-12-07): API keys wait for the first thing that needs one.
- **Alternatives:**
  - **Waiting for a real order on staging.** Not taken (the owner): no order has been placed there yet, so checkout and refunds with real money are unproven. The order comes before the launch, not the freeze.
  - **Waiting for the site's launch.** Not taken (the owner): what staging has found so far was faults, not contract changes.
  - **The kernel at 1.0.0 now.** Not taken (the owner): all 18 modules would change what they require, the site would take everything again just before its launch, and a breaking fix found there would make it 2.0.0.
  - **The three modules at 1.0.0.** Not taken (the owner): shop takes payments `^0.1.6`, so shop would move too, and they'd be 1.0.0 on a kernel that is still a dev build.
- **Consequences:**
  - `stable` says a module passes the gate, not that its number is 1.0.
  - Until the launch the spec says 1.0 and the kernel 0.1.0-dev.
  - A module built from here on, licensing's beat store among them, uses v1.0 as it is or adds to it. One that needs a break asks the owner first.
- **See:** SPEC.md 13, 16 and 19; decisions 0005, 0029, 0094 and 0102; `dev plans/2026-12-06-v1-gate-evidence.md`.
