"""What each part of CI's Python tests runs and measures.

    python -m tools.ci_parts selling            # pytest's paths and coverage's folders
    python -m tools.ci_parts selling --modules  # its modules, for tools.module_coverage

CI runs the Python tests as three jobs side by side (`.github/workflows/ci.yml`), each with a limit
of 45 minutes: the kernel's, with the tools and the CLI; the modules that sell, whose tests take the
longest, a purchase each; and every other module. The last is what's left, so a new module is run
and measured there with nothing to add here, and only `SELLING` ever changes.

Exits 0, or 2 for a part that isn't one.
"""

from __future__ import annotations

import sys
from pathlib import Path

from tools.module_coverage import ROOT, built

PARTS = ("kernel", "selling", "modules")

#: The kernel's part: its test folders and what they measure.
KERNEL_TESTS = ("kernel/tests", "tests", "cli/tests")
KERNEL_MEASURES = ("kernel/backend/kernel", "harness", "tools", "cli/mechframe")

#: The modules that take money or hand over what was bought. They run each other's code, so a part
#: that had only some of them would measure the rest short.
SELLING = ("chargebacks", "downloads", "licensing", "payments", "shop")


def modules(part: str, root: Path = ROOT) -> list[str]:
    """The built modules whose tests `part` runs, in id order."""
    if part == "kernel":
        return []
    return [name for name in built(root) if (name in SELLING) == (part == "selling")]


def arguments(part: str, root: Path = ROOT) -> list[str]:
    """`part`'s arguments to pytest. The modules' part is `modules` without the ones that sell, so
    it has whatever else is in there."""
    if part == "kernel":
        return [*KERNEL_TESTS, *(f"--cov={folder}" for folder in KERNEL_MEASURES)]
    if part == "selling":
        paths = [f"modules/{name}" for name in SELLING]
    else:
        paths = ["modules", *(f"--ignore=modules/{name}" for name in SELLING)]
    return [*paths, *(f"--cov=modules/{name}" for name in modules(part, root))]


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args[:1] not in [[part] for part in PARTS] or args[1:] not in ([], ["--modules"]):
        print(f"Give one part, {', '.join(PARTS)}, and --modules or nothing", file=sys.stderr)
        return 2
    print(" ".join(modules(args[0]) if args[1:] else arguments(args[0])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
