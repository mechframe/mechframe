"""A migration not marked `destructive = True` leaves the version before it working (SPEC.md
section 10; decision 0130).

A site that went live unwell goes back to the code it had, and a host puts code back, never the
database. So the old code runs on the new tables, and what it reads and writes must still be there.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
#: Written before the rule, and long since run on every site.
BEFORE = {"0008_audit.py": "renames a table"}
_GONE = {
    "drop_table": "drops a table",
    "drop_column": "drops a column",
    "rename_table": "renames a table",
}
_SQL = re.compile(
    r"\b(DROP\s+(TABLE|COLUMN|VIEW|TYPE)|TRUNCATE\s+(TABLE\s+)?\w|DELETE\s+FROM"
    r"|ALTER\s+TABLE\s+\S+\s+RENAME\s+(TO|COLUMN)|SET\s+NOT\s+NULL)\b",
    re.IGNORECASE,
)


def _is(node: ast.expr | None, value: object) -> bool:
    return isinstance(node, ast.Constant) and node.value is value


def _marked(tree: ast.Module) -> bool:
    for node in tree.body:
        targets = node.targets if isinstance(node, ast.Assign) else []
        if isinstance(node, ast.AnnAssign):
            targets = [node.target]
        if any(isinstance(each, ast.Name) and each.id == "destructive" for each in targets):
            assert isinstance(node, ast.Assign | ast.AnnAssign)
            return not _is(node.value, False)
    return False


def _trouble(call: ast.Call) -> str | None:
    """What an `op.<name>(...)` takes from the version before it."""
    if not (
        isinstance(call.func, ast.Attribute)
        and isinstance(call.func.value, ast.Name)
        and call.func.value.id in {"op", "batch_op", "batch"}
    ):
        return None
    name = call.func.attr
    given = {each.arg: each.value for each in call.keywords}
    if name in _GONE:
        return _GONE[name]
    if name == "alter_column":
        if "new_column_name" in given:
            return "renames a column"
        if "type_" in given:
            return "changes a column's type"
        if _is(given.get("nullable"), False):
            return "makes a column required"
    if name == "add_column":
        for column in (each for each in call.args if isinstance(each, ast.Call)):
            of = {each.arg: each.value for each in column.keywords}
            if _is(of.get("nullable"), False) and "server_default" not in of:
                return "adds a required column with no server default"
    return None


def takes_away(text: str) -> list[str]:
    """Each way a migration's upgrade breaks the version before it, unless it says it's destructive.
    Its `downgrade` is left out: that is what taking away is for."""
    tree = ast.parse(text)
    if _marked(tree):
        return []
    found = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "downgrade":
            continue
        for each in ast.walk(node):
            said = _trouble(each) if isinstance(each, ast.Call) else None
            if said:
                found.append(said)
            if isinstance(each, ast.Constant) and isinstance(each.value, str):
                words = _SQL.search(each.value)
                if words and not isinstance(node, ast.Expr):  # the module's docstring may say it
                    found.append(f"runs {' '.join(words[1].upper().split())}")
    return found


MIGRATIONS = sorted(
    [*(ROOT / "kernel" / "migrations").glob("*.py"), *ROOT.glob("modules/*/migrations/*.py")]
)


def test_there_are_migrations_to_read() -> None:
    assert len(MIGRATIONS) > 50


@pytest.mark.parametrize("path", MIGRATIONS, ids=lambda path: path.name)
def test_the_version_before_it_still_works(path: Path) -> None:
    found = takes_away(path.read_text("utf-8"))
    if path.name in BEFORE:
        assert found == [BEFORE[path.name]]
        return
    assert found == [], (
        f"{path.name} {' and '.join(found)}, so a site that goes back to the version before it "
        "breaks. Add beside what's there and take the old away in a later version, or mark it "
        "destructive = True, which waits for the site's owner (SPEC.md section 10)."
    )


UPGRADE = "revision = 'x_1'\n{mark}\n\ndef upgrade() -> None:\n    {step}\n"


@pytest.mark.parametrize(
    ("step", "said"),
    [
        ("op.drop_table('a')", "drops a table"),
        ("op.drop_column('a', 'b')", "drops a column"),
        ("op.rename_table('a', 'b')", "renames a table"),
        ("op.alter_column('a', 'b', new_column_name='c')", "renames a column"),
        ("op.alter_column('a', 'b', type_=sa.Text())", "changes a column's type"),
        ("op.alter_column('a', 'b', nullable=False)", "makes a column required"),
        (
            "op.add_column('a', sa.Column('b', sa.Text(), nullable=False))",
            "adds a required column with no server default",
        ),
        ("op.execute('DELETE FROM a')", "runs DELETE FROM"),
        ("op.execute('ALTER TABLE a RENAME COLUMN b TO c')", "runs ALTER TABLE A RENAME COLUMN"),
        ("op.execute('alter table a alter b set not null')", "runs SET NOT NULL"),
    ],
)
def test_what_takes_away_is_found_unless_it_says_so(step: str, said: str) -> None:
    assert takes_away(UPGRADE.format(mark="", step=step)) == [said]
    assert takes_away(UPGRADE.format(mark="destructive = False", step=step)) == [said]
    assert takes_away(UPGRADE.format(mark="destructive = True", step=step)) == []


@pytest.mark.parametrize(
    "step",
    [
        "op.create_table('a', sa.Column('b', sa.Text(), nullable=False))",
        "op.add_column('a', sa.Column('b', sa.Text(), nullable=True))",
        "op.add_column('a', sa.Column('b', sa.Text(), nullable=False, server_default=''))",
        "op.alter_column('a', 'b', nullable=True)",
        "op.drop_constraint('ck_a', 'a', type_='check')",
        "op.drop_index('ix_a')",
        "op.execute('CREATE TRIGGER a BEFORE UPDATE OR DELETE ON b')",
    ],
)
def test_what_only_adds_or_loosens_passes(step: str) -> None:
    assert takes_away(UPGRADE.format(mark="", step=step)) == []


def test_a_downgrade_may_take_away() -> None:
    assert takes_away("def downgrade() -> None:\n    op.drop_table('a')\n") == []
