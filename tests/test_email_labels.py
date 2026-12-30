"""Every email a module sends has a name staff know it by (SPEC 6, decision 0128).

Without a `label` the Email log calls an email by its template's own name,
"Order paid" for the notice to staff and "Ready" for a buyer's downloads.
"""

import importlib
from pathlib import Path

import pytest

from kernel import email

MODULES = Path(__file__).resolve().parent.parent / "modules"

# The beat store's own work names its emails (licensing 0.1.3).
NAMED_LATER = {"licensing"}


def _declared() -> list[object]:
    found = []
    for path in sorted(MODULES.glob("[a-z]*/backend/*/emails.py")):
        module, package = path.parts[-4], path.parts[-2]
        for name in importlib.import_module(f"{package}.emails").EMAILS:
            late = pytest.mark.xfail(module in NAMED_LATER, reason="named later", strict=False)
            found.append(pytest.param(package, name, id=name, marks=late))
    return found


@pytest.mark.parametrize(("package", "name"), _declared())
def test_every_email_has_a_name_for_staff(package: str, name: str) -> None:
    template: email.Template = importlib.import_module(f"{package}.emails").EMAILS[name]
    assert template.label


def test_no_two_emails_of_a_module_share_a_name() -> None:
    for path in sorted(MODULES.glob("[a-z]*/backend/*/emails.py")):
        emails = importlib.import_module(f"{path.parts[-2]}.emails").EMAILS
        labels = [each.label for each in emails.values() if each.label]
        assert len(labels) == len(set(labels)), path
