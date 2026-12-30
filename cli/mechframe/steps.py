"""The commands the CLI tells someone to run next, as this computer writes them.

Every site is worked on from its own folder with its own `.venv`, whose Python is
at another path on Windows than anywhere else, and PowerShell sets a variable and
joins commands its own way. The CLI runs none of these itself (K5 contract §6).
"""

from __future__ import annotations

import shlex
import shutil
import sys

WINDOWS = "win32"
PINS = "-r requirements.txt -r requirements-dev.txt"
#: The Python a site runs live (its Dockerfile); its tests pass on a newer one too.
LIVE = "3.12"


def _windows() -> bool:
    return sys.platform == WINDOWS


def python(arguments: str) -> str:
    """The site's own Python, with `arguments`."""
    own = ".venv/Scripts/python.exe" if _windows() else ".venv/bin/python"
    return f"{own} {arguments}"


def _a_python() -> str:
    """A Python this computer has: a live site's own where it's found, or the one running this."""
    mine = f"{sys.version_info[0]}.{sys.version_info[1]}"
    if _windows():
        return f"py -{mine}" if shutil.which("py") else f'& "{sys.executable}"'
    for version in (LIVE, mine):
        if shutil.which(f"python{version}"):
            return f"python{version}"
    return shlex.quote(sys.executable)


def make_venv() -> str:
    return f"{_a_python()} -m venv .venv"


def install() -> str:
    return python(f"-m pip install --require-hashes {PINS}")


def on_the_path() -> str:
    """`backend` on Python's path, for the rest of the terminal's life."""
    return '$env:PYTHONPATH = "backend"' if _windows() else "export PYTHONPATH=backend"


def migrate(module_id: str | None = None) -> str:
    head = f" {module_id}@head" if module_id else ""
    return python(f"-m app.migrations upgrade{head}")


def test_server() -> str:
    """Where the tests make their databases. Without one they skip most of what they check, and
    still pass, so it's asked for."""
    url = "postgresql://<user>:<password>@localhost:5432/postgres"
    if _windows():
        return f'$env:TEST_DATABASE_URL = "{url}"; $env:MECHFRAME_REQUIRE_DB = "1"'
    return f"export TEST_DATABASE_URL='{url}' MECHFRAME_REQUIRE_DB=1"


def tests() -> str:
    return python("-m pytest backend/tests")


def in_web(*commands: str) -> str:
    """Commands run in `web/`, and back."""
    joined = ("; " if _windows() else " && ").join(commands)
    return f"cd web; {joined}; cd .." if _windows() else f"(cd web && {joined})"


def check(site: object) -> str:
    return f'and from MechFrame\'s checkout: python -m mechframe check --site "{site}"'
