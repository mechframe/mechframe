"""pip-audit, with the advisories the project has accepted for a while
(decision 0116).

    python -m tools.pip_audit                # MechFrame's own pins
    python -m tools.pip_audit --site <dir>   # a site's, by MechFrame's list (its CI runs this)

pip-audit fails on any known vulnerability in the pinned dependencies. When no
release fixes one, no upgrade can clear it, and CI stays red for every pull
request until upstream ships. This runs pip-audit over the requirements files
and fails on:

- any advisory not listed in `tools/pip_audit_allow.json` for that package;
- a listed one that a release fixes;
- a listed one whose `until` date has passed, or lies more than 90 days ahead
  (an allowance is renewed on purpose, never left standing);
- a listed one pip-audit no longer reports, so the list can't outlive its reasons;
- a listed package with a release newer than the entry's `latest`, which may
  carry the fix before the advisory says so. Upgrade if it does, or set `latest`
  to it on purpose;
- a listed one whose `unused` part of the package our own code names.

Each entry names the advisory (its GHSA id; any alias matches), the package, why
it's accepted, until when, the package's newest version when it was accepted,
and the names in the package that carry the flaw and that nothing here uses.
These packages reach production, unlike tools/npm_audit.py's: accept only an
advisory with no fixed version, in a part of the package that no code here
uses, with the owner's yes, and say so in the pull request.

A site's pins are MechFrame's, so what's accepted here is accepted there, for the
same time and by the same rules, and nothing a site adds to its own files can
accept more. Its own code is searched for `unused`. A listed advisory the site's
pins don't have is no fault of the site's, so it isn't one.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from functools import partial
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
ALLOW = ROOT / "tools" / "pip_audit_allow.json"
REQUIREMENTS = ("requirements.txt", "requirements-dev.txt")
#: `mechframe mcp`'s, which no site has (decision 0145).
OWN = ("requirements-mcp.txt",)
OPTIONS = (
    *("--strict", "--progress-spinner", "off"),
    *("--require-hashes", "--disable-pip", "--format", "json"),
)
#: The longest an allowance may run from today.
LONGEST = timedelta(days=90)
#: Where the code that a site or its build runs is. The tests may name anything.
CODE = ("cli", "harness", "kernel", "modules", "templates", "tools")
#: Where a site keeps the kernel, its modules and its own code.
SITE_CODE = ("backend",)


@dataclass(frozen=True)
class Found:
    """An advisory pip-audit reports, in one package."""

    ident: str
    names: frozenset[str]
    package: str
    version: str
    fixed: tuple[str, ...]


def advisories(report: Any) -> list[Found]:
    """What `pip-audit --format json` found. Raises ValueError when it didn't
    check every package it lists, or lists none."""
    packages = report.get("dependencies") if isinstance(report, Mapping) else None
    if not isinstance(packages, list) or not packages:
        raise ValueError(f"pip-audit didn't report: {json.dumps(report)[:500]}")
    found = []
    for package in packages:
        if not isinstance(package.get("vulns"), list):
            raise ValueError(f"pip-audit didn't check {json.dumps(package)[:200]}")
        for vuln in package["vulns"]:
            found.append(
                Found(
                    ident=str(vuln["id"]),
                    names=frozenset({str(vuln["id"]), *map(str, vuln.get("aliases", []))}),
                    package=str(package["name"]),
                    version=str(package["version"]),
                    fixed=tuple(map(str, vuln.get("fix_versions", []))),
                )
            )
    return found


def used(name: str, *, root: Path = ROOT, code: Sequence[str] = CODE) -> list[str]:
    """The Python files a site or its build runs that have the word `name`,
    in an import, a string or anywhere else."""
    word = re.compile(rf"\b{re.escape(name)}\b")
    files = []
    for folder in code:
        for where, inside, names in os.walk(root / folder):
            inside[:] = [each for each in inside if each not in {"node_modules", "tests"}]
            for file in (Path(where) / each for each in names if each.endswith(".py")):
                if word.search(file.read_text("utf-8")):
                    files.append(file.relative_to(root).as_posix())
    return sorted(files)


def check(
    report: Any,
    allowed: Sequence[Mapping[str, Any]],
    *,
    today: date,
    newest: Mapping[str, str],
    used: Callable[[str], Sequence[str]] = used,
    site: bool = False,
) -> list[str]:
    """What's wrong, if anything. `newest` is each allowed package's newest
    release, and `used` finds the code that names a part of one. `site` is
    whether the pins are a site's, which may lack what the list allows."""
    found = advisories(report)
    problems: list[str] = []
    covered: set[Found] = set()
    for entry in allowed:
        lacks = _lacks(entry)
        if lacks:
            problems.append(f"{entry.get('id') or 'An entry'} needs {lacks}.")
            continue
        hits = [
            each for each in found if entry["id"] in each.names and entry["package"] == each.package
        ]
        # Whatever is wrong with an entry is said once, not again as "not allowed".
        covered.update(hits)
        if site and not hits:
            continue
        problems += _ended(entry, hits, today, newest, used)
    for each in found:
        if each not in covered:
            what = f"{each.ident} ({each.package} {each.version}) isn't allowed"
            problems.append(
                f"{what}: upgrade to {' or '.join(each.fixed)}."
                if each.fixed
                else f"{what}, and no release fixes it: SPEC 16 says when it may go in {ALLOW.name}."
            )
    return problems


def _lacks(entry: Mapping[str, Any]) -> str:
    """What an entry must have and doesn't, or nothing."""
    for field in ("id", "package", "why", "latest"):
        if not str(entry.get(field, "")).strip():
            return f"its `{field}`"
    try:
        date.fromisoformat(str(entry.get("until", "")))
    except ValueError:
        return "`until`, a date such as 2026-12-31"
    unused = entry.get("unused")
    if not isinstance(unused, list) or not unused or not all(str(each).strip() for each in unused):
        return "`unused`, the names in the package that carry the flaw and nothing here uses"
    return ""


def _ended(
    entry: Mapping[str, Any],
    hits: Sequence[Found],
    today: date,
    newest: Mapping[str, str],
    used: Callable[[str], Sequence[str]],
) -> list[str]:
    """Why an allowance no longer holds, if it doesn't."""
    ident, package, latest = entry["id"], entry["package"], entry["latest"]
    until = date.fromisoformat(entry["until"])
    if not hits:
        return [
            f"{ident} is allowed but pip-audit no longer reports it in {package}: remove it from "
            f"{ALLOW.name}."
        ]
    problems = []
    if until < today:
        problems.append(f"{ident}'s allowance ended on {until}: upgrade, or renew it on purpose.")
    elif until > today + LONGEST:
        problems.append(f"{ident}'s allowance runs past {today + LONGEST}: 90 days at most.")
    fixed = sorted({version for each in hits for version in each.fixed})
    if fixed:
        problems.append(
            f"{ident} is fixed in {package} {' or '.join(fixed)}: upgrade, and remove it from "
            f"{ALLOW.name}."
        )
    elif newest.get(package) != latest:
        release = newest.get(package)
        problems.append(
            f"{package} {release} is out since {ident} was allowed at {latest}: if it fixes the "
            f"advisory, upgrade and remove the entry; if not, set `latest` to {release}."
        )
    for name in entry["unused"]:
        files = used(name)
        if files:
            problems.append(
                f"{ident} is allowed because nothing here uses {name}, but {', '.join(files)} "
                "names it."
            )
    return problems


def _newest(package: str) -> str:
    """The package's newest release on PyPI, leaving out pre-releases."""
    url = f"https://pypi.org/pypi/{package}/json"
    with urllib.request.urlopen(url, timeout=30) as answer:
        return str(json.load(answer)["info"]["version"])


def main(argv: Sequence[str] = (), *, today: date | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tools.pip_audit")
    parser.add_argument("--site", type=Path, help="a site's folder (default: MechFrame itself)")
    site: Path | None = parser.parse_args(argv).site
    today = today or date.today()
    files = [part for file in (*REQUIREMENTS, *(() if site else OWN)) for part in ("-r", file)]
    ran = subprocess.run(  # noqa: S603  (pip-audit itself, a fixed command)
        [sys.executable, "-m", "pip_audit", *OPTIONS, *files],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=site or ROOT,
        check=False,
    )
    try:
        try:
            report = json.loads(ran.stdout)
        except ValueError:
            raise ValueError(f"it stopped with {ran.returncode}: {ran.stderr[-2000:]}") from None
        found = advisories(report)
        # It answers 1 when it found something and 0 when it didn't. Anything else broke.
        if ran.returncode != (1 if found else 0):
            raise ValueError(f"it stopped with {ran.returncode}: {ran.stderr[-2000:]}")
        allowed = json.loads(ALLOW.read_text("utf-8"))["allow"]
        packages = sorted({str(entry.get("package", "")) for entry in allowed} - {""})
        newest = {package: _newest(package) for package in packages}
        problems = check(
            report,
            allowed,
            today=today,
            newest=newest,
            used=partial(used, root=site, code=SITE_CODE) if site else used,
            site=site is not None,
        )
    except (OSError, ValueError, KeyError) as error:
        print(f"Couldn't check pip-audit: {error}", file=sys.stderr)
        return 2
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        return 1
    accepted = ", ".join(f"{entry['id']} until {entry['until']}" for entry in allowed)
    print(
        f"pip-audit: nothing but the allowed advisories ({accepted})."
        if accepted
        else "pip-audit: no known vulnerabilities."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
