# 0094: The quality gate's Docs row names CI's check

- **Date:** 2026-12-07
- **Status:** Decided. The owner picked "Reword SPEC 16" on 2026-12-07, one of the v1.0 gate's questions (`dev plans/2026-12-06-v1-gate-evidence.md`).
- **Context:** SPEC 16's Docs row (`module.json` validates; `MODULE.md` has every required section) named `mechframe check` as its tool, but section 12's list of what `check` reports never included `MODULE.md`, and `check` never looked at it. #227 put the row in CI: `tools.validate_schemas` checks every module's `module.json` against the schema and its `MODULE.md` for SPEC 17's eight sections, on every pull request.
- **Decision:** the row's tool is `tools.validate_schemas` in CI, over the repo's modules. `mechframe check` stays as section 12 describes it.
- **Alternatives:** `mechframe check` also names a site's copied `MODULE.md` missing a section, reported like an edit, not failing the site (a line in section 12). Not taken: a site's copies are MechFrame's, already checked in CI before they're copied, and `check` already reports any edit to them.
- **Consequences:** SPEC 16's row and its change log. Nothing in the code changes.
- **See:** #227; SPEC 12, 16 and 17.
