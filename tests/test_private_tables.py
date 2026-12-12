"""No module names one of the kernel's tables (SPEC.md section 6; decision 0105):
it asks the kernel's public surface, `kernel.people` for accounts and roles, so
the kernel may change its tables. A foreign key to `auth_user` is allowed
(SPEC.md section 10), and it's the one way a module's code may name one."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

import kernel.auth.models
import kernel.models  # noqa: F401  (its tables join the metadata)
from kernel import Base

ROOT = Path(__file__).resolve().parent.parent
#: The kernel's own tables, as its models declare them.
TABLES = sorted(name for name in Base.metadata.tables if name.startswith(("auth_", "kernel_")))
NAMED = re.compile(rf"\b(?:{'|'.join(TABLES)})\b")
FOREIGN_KEY = "auth_user.id"
#: The modules still to move, each taken off by the PR that moves it (decision 0105's second).
WAITING = frozenset({"blog", "comments", "downloads", "media", "pages", "portfolio", "roster"})


def _modules() -> list[Path]:
    return sorted(
        found.parent
        for found in (ROOT / "modules").glob("*/module.json")
        if not found.parent.name.startswith("_") or found.parent.name == "_template"
    )


def named_in(code: str) -> set[str]:
    """The kernel's tables a string in `code` names, docstrings and foreign keys aside."""
    tree = ast.parse(code)
    docstrings = {
        id(node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
    }
    return {
        found
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in docstrings
        and node.value != FOREIGN_KEY
        for found in NAMED.findall(node.value)
    }


def _named_by(module: Path) -> set[str]:
    return {
        name
        for path in (module / "backend").rglob("*.py")
        for name in named_in(path.read_text(encoding="utf-8"))
    }


def test_the_guard_sees_a_table_and_raw_sql_and_passes_a_foreign_key_and_words() -> None:
    assert named_in('people = sa.table("auth_user", sa.column("id"))') == {"auth_user"}
    assert named_in('text("SELECT 1 FROM auth_user_role")') == {"auth_user_role"}
    assert named_in('tickets = sa.table("kernel_upload")') == {"kernel_upload"}
    assert named_in('ForeignKey("auth_user.id", ondelete="CASCADE")') == set()
    assert named_in('"""As `auth_user.email_normal`."""\n# auth_user\n') == set()


@pytest.mark.parametrize("module", _modules(), ids=lambda path: path.name)
def test_a_module_names_none_of_the_kernel_s_tables(module: Path) -> None:
    named = _named_by(module)
    if module.name in WAITING:
        assert named, f"{module.name} has moved: take it off WAITING"
        return
    assert not named, (
        f"{module.name} names the kernel's {', '.join(sorted(named))}: ask `kernel.people`, or "
        "another part of the kernel's public surface, instead (decision 0105)"
    )
