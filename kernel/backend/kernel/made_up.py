"""Made-up people (hook 21, decision 0168; contract `dev plans/contracts/test-copy.md`
§2; SPEC.md sections 6 and 7).

A test copy of a live site keeps its content and none of its people. What becomes of
each column is the module's to say, since only it knows what a column holds: its
`privacy.py` gives `MADE_UP`, a stand-in for each column of each of its tables that
could hold words.

    from kernel import made_up

    MADE_UP: made_up.MadeUp = {
        "contact_message": {
            "name": made_up.name_by("user_id", "email_normal"),
            "email": made_up.EMAIL,
            "email_normal": made_up.EMAIL,
            "message": made_up.WORDS,
            **made_up.kept("topic", "topic_label", "status", "held_reason"),
        },
        "contact_seen": made_up.EMPTIED,
    }

- **Every column that could hold words is named**, the kept ones too (`kept`): a column
  added later and not named stops the next copy (`Unsure`), and MechFrame's own tests,
  before it can take somebody's words along. Ids, numbers, dates and switches are kept
  without being named, and so is a column Postgres works out from the others.
- **Left out means emptied.** A table of a module that keeps something about people
  (`data_hooks`) and doesn't say what becomes of it, and a table no installed module
  owns, comes along empty, and the copy says which.
- **A module that keeps nothing about people** has no `privacy.py`, and its tables come
  along as they are.
- **One person is one made-up person.** An address is always the same stand-in, whatever
  its table, so a buyer's order, comments and account still belong together. Each copy
  has a salt of its own, thrown away with it: nobody can work back from the stand-in.

It's all done in the database, a statement a table, in the caller's one transaction.
Nothing here is for a live site's own database: `kernel.copies` says what is.
"""

from __future__ import annotations

import json
import re
import secrets
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Any, Final

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from kernel import clock
from kernel.auth.accounts import normal_email
from kernel.auth.models import User, UserRole
from kernel.models import CopyMark

if TYPE_CHECKING:
    from kernel.modules import InstalledModule

#: Where made-up addresses are: no mail can ever reach it (RFC 2606).
DOMAIN: Final = "example.invalid"


def _each(words: str) -> list[str]:
    return words.split()


_LOREM: Final = (
    "These words stand in for what somebody wrote on the live site. They are as long as the "
    "real ones were, so a page looks the way it does there, and they say nothing about "
    "anyone. Nobody typed them, and nobody has to read them to the end. "
)
_FIRST: Final = _each(
    "Ada Alex Amara Andre Anika Ari Bea Ben Camille Carlos Cleo Dana Dev Elena Eli Emre Esme "
    "Farah Felix Gia Hana Hugo Ida Imani Iris Ivan Jae Jo Kai Kofi Lana Leo Lina Luis Maya "
    "Milo Mina Nadia Nia Noor Omar Otis Priya Quinn Rafa Remy Rosa Sam Sana Theo Tess Uma "
    "Vera Wes Yara Yuki Zane Zoe"
)
_LAST: Final = _each(
    "Abbott Adeyemi Alvarez Banks Bauer Bell Brandt Castillo Chen Cole Costa Cruz Dalton "
    "Diaz Doyle Ellis Farrow Fields Flores Fox Garner Hale Hayes Ito Jansen Kaya Keller Kim "
    "Lane Larsen Lowe Marsh Mendez Moreau Nair Novak Okafor Ortiz Park Patel Quist Reyes "
    "Rossi Sato Shaw Silva Stone Tanaka Torres Vance Vega Voss Walsh Ward Webb West Wolfe "
    "Young Zhang Ziegler"
)


class Unsure(Exception):
    """The site can't be copied: nobody says what becomes of something in it, or what's
    said doesn't fit. Its text is for the person who asked, and names no person."""


@dataclass(frozen=True)
class _Column:
    """A column as Postgres has it."""

    name: str
    #: Postgres's own name for its type: `varchar`, `_text`, `jsonb`.
    type: str
    nullable: bool
    #: Ids, numbers, dates, switches, and what Postgres works out itself: kept unnamed.
    safe: bool

    @property
    def sql(self) -> str:
        return _quoted(self.name)


@dataclass(frozen=True)
class StandIn:
    """What a column's values become. Made by this module's names, never by hand."""

    what: str
    #: The column's new value, as SQL; None keeps it.
    make: Callable[[_Column], str] | None = None
    #: The values the SQL names, beside `salt`.
    values: Mapping[str, Any] = field(default_factory=dict, compare=False)
    #: The columns of the row it reads besides its own.
    reads: tuple[str, ...] = ()
    #: Whether it takes only a column of words, never JSON or a list.
    words_only: bool = True
    #: Whether the column must be one that may be empty.
    nulls: bool = False


#: A table that comes along with no rows.
EMPTIED: Final = StandIn("emptied")

Table = Mapping[str, StandIn] | StandIn
MadeUp = Mapping[str, Table]


def _quoted(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _hash(value: str) -> str:
    """`value`, an SQL expression, as 32 bytes nobody can work back from."""
    return f"sha256(convert_to(CAST(:salt AS text) || {value}, 'UTF8'))"


def _unless_blank(column: _Column, value: str) -> str:
    """`value`, where the column holds anything: nothing stays nothing."""
    return f"CASE WHEN coalesce({column.sql}, '') = '' THEN {column.sql} ELSE {value} END"


def _lorem(length: str) -> str:
    words = "CAST(:lorem AS text)"
    return f"rtrim(left(repeat({words}, {length} / length({words}) + 1), {length}))"


#: As it is on the live site.
KEEP: Final = StandIn("kept", words_only=False)
#: Nothing, in a column that may be empty.
NOTHING: Final = StandIn("nothing", lambda column: "NULL", words_only=False, nulls=True)
#: No words, in a column that may not be.
BLANK: Final = StandIn("blank", lambda column: f"left({column.sql}, 0)")
#: Other words of the same length.
WORDS: Final = StandIn(
    "words",
    lambda column: _unless_blank(column, _lorem(f"length({column.sql})")),
    {"lorem": _LOREM},
)
#: An address no mail reaches, the same one wherever the real one stood.
EMAIL: Final = StandIn(
    "address",
    lambda column: _unless_blank(
        column,
        f"'person-' || left(encode({_hash(f'lower(btrim({column.sql}))')}, 'hex'), 16)"
        f" || '@{DOMAIN}'",
    ),
)
#: Other characters of the same length, 0-9 and a-f: for a hash, or an id somewhere else.
CODE: Final = StandIn(
    "code",
    lambda column: _unless_blank(
        column,
        f"left(repeat(encode({_hash(column.sql)}, 'hex'), length({column.sql}) / 64 + 1), "
        f"length({column.sql}))",
    ),
)


def kept(*columns: str) -> dict[str, StandIn]:
    """`{column: KEEP}` for each: what the site itself says, which names nobody who
    visits it."""
    return dict.fromkeys(columns, KEEP)


def html_of(column: str) -> StandIn:
    """Other words as HTML, in place of what a page shows of the words in `column`."""
    return StandIn(
        f"html of {column}",
        lambda own: _unless_blank(
            own, f"'<p>' || coalesce({_lorem(f'length({_quoted(column)})')}, '') || '</p>'"
        ),
        {"lorem": _LOREM},
        reads=(column,),
    )


def name_by(*columns: str) -> StandIn:
    """A made-up name, the same one wherever the first of `columns` that isn't empty is the
    same: an account's id, then an address. An account's own name goes by its id."""
    if not columns:
        raise ValueError("A made-up name goes by a column: name_by('user_id', 'email_normal').")

    def make(own: _Column) -> str:
        keys = [f"nullif(lower(btrim(CAST({_quoted(each)} AS text))), '')" for each in columns]
        key = _hash(f"coalesce({', '.join((*keys, own.sql))})")
        first, last = (
            f"(CAST(:{names} AS text[]))[1 + (get_byte({key}, {at}) * 256 + "
            f"get_byte({key}, {at + 1})) % {len(of)}]"
            for names, of, at in (("firsts", _FIRST, 0), ("lasts", _LAST, 2))
        )
        return _unless_blank(own, f"{first} || ' ' || {last}")

    return StandIn(
        f"name by {', '.join(columns)}", make, {"firsts": _FIRST, "lasts": _LAST}, reads=columns
    )


#: 0, 1, 8 and 9 as letters, so every character is one of A-Z2-7.
_AS_LETTERS = "translate(upper(encode({hash}, 'hex')), '0189', 'GHJK')"


def code_like(shape: str) -> StandIn:
    """A code of this shape, each `?` in it a character of A-Z2-7: `code_like("LIC-????")`."""
    parts = re.findall(r"\?+|[^?]+", shape)
    if "?" not in shape or shape.count("?") > 64 or "'" in shape or ":" in shape:
        raise ValueError(f"{shape!r} is no shape: 1 to 64 `?`, and no ' or : in it.")

    def make(column: _Column) -> str:
        letters = _AS_LETTERS.format(hash=_hash(column.sql))
        at, found = 1, []
        for part in parts:
            if part.startswith("?"):
                found.append(f"substr({letters}, {at}, {len(part)})")
                at += len(part)
            else:
                found.append(f"'{part}'")
        return _unless_blank(column, " || ".join(found))

    return StandIn(f"code like {shape}", make)


_FIXED = re.compile(r"[a-z][a-z0-9_]*")


def fixed(name: str, value: str | dict[str, Any] | list[Any]) -> StandIn:
    """The same value in every row that has one: a card's last four, a postal address.
    `name` is a word of the module's own for it, such as `card`."""
    if not _FIXED.fullmatch(name):
        raise ValueError(f"{name!r} is no name for a fixed value: a word of a-z, 0-9 and _.")
    key = f"fixed_{name}"
    if isinstance(value, str):
        return StandIn(
            f"fixed {name}",
            lambda column: _unless_blank(column, f"CAST(:{key} AS text)"),
            {key: value},
        )
    return StandIn(
        f"fixed {name}",
        lambda column: (
            f"CASE WHEN {column.sql} IS NULL THEN NULL ELSE "
            f"CAST(CAST(:{key} AS text) AS {column.type}) END"
        ),
        {key: json.dumps(value)},
        words_only=False,
    )


#: What becomes of the kernel's own tables. What proves who somebody is, what they were
#: sent and what they did never leaves; nor does what was waiting to be done. Site search
#: names people by their accounts, so it comes along empty and is made again.
KERNEL: Final[MadeUp] = {
    "alembic_version": kept("version_num"),
    "auth_user": {
        "email": EMAIL,
        "email_normal": EMAIL,
        "password_hash": NOTHING,
        "display_name": name_by("id"),
        **kept("status"),
    },
    "auth_role": kept("id", "name", "description"),
    "auth_role_permission": kept("role_id", "permission"),
    "auth_user_role": kept("role_id"),
    "auth_permission_override": kept(
        "role_id", "permission", "resource_type", "resource_id", "effect"
    ),
    "auth_api_key": EMPTIED,
    "auth_identity": EMPTIED,
    "auth_passkey": EMPTIED,
    "auth_recovery_code": EMPTIED,
    "auth_session": EMPTIED,
    "auth_token": EMPTIED,
    "auth_totp": EMPTIED,
    "kernel_audit_event": EMPTIED,
    "kernel_copy_mark": EMPTIED,
    "kernel_export": EMPTIED,
    "kernel_job": EMPTIED,
    "kernel_job_schedule": kept("name"),
    "kernel_moderation_case": {
        "excerpt": WORDS,
        "author_name": name_by("author_id"),
        **kept("target_type", "target_id", "source", "status", "link", "what", "outcome"),
    },
    "kernel_moderation_report": {"note": WORDS, **kept("reason")},
    "kernel_module_state": kept("module_id"),
    "kernel_notification": EMPTIED,
    "kernel_notification_preference": kept("key"),
    # What staff wrote, in the versions kept of it: people are in there by id alone.
    "kernel_revision": kept("type", "title", "fields"),
    "kernel_search_document": EMPTIED,
    "kernel_setting": kept("module_id", "values"),
    "kernel_setting_version": kept("module_id", "values", "changed", "via"),
    "kernel_term": kept("slug", "label"),
    "kernel_term_link": kept("content_type"),
    "kernel_trash": kept("type", "title", "fields", "aside", "holds"),
    "kernel_upload": EMPTIED,
    "kernel_vocabulary": kept("key", "label"),
    "kernel_writing_style": kept("name", "description", "voice_rules", "avoid", "samples"),
}


# --- what each module says -------------------------------------------------------------------


@dataclass(frozen=True)
class Module:
    """A module's tables, and what it says of them."""

    id: str
    tables: frozenset[str]
    #: None when it says nothing: kept as they are, or emptied, as `about_people` says.
    made_up: MadeUp | None
    about_people: bool


_modules: tuple[Module, ...] = ()


def _checked(module_id: str, tables: frozenset[str], said: object) -> MadeUp:
    where = f"{module_id}'s MADE_UP"
    if not isinstance(said, Mapping) or not said:
        raise ValueError(f"{where} is {{table: {{column: stand-in}}}} (kernel.made_up).")
    if strangers := sorted(set(said) - tables):
        raise ValueError(f"{where} names {', '.join(strangers)}, which its module.json doesn't.")
    for table, columns in said.items():
        if columns is EMPTIED:
            continue
        if not isinstance(columns, Mapping) or not all(
            isinstance(name, str) and isinstance(each, StandIn) and each is not EMPTIED
            for name, each in columns.items()
        ):
            raise ValueError(
                f"{where} says what becomes of {table}: EMPTIED, or a stand-in for each column."
            )
    return said


def build(installed: Iterable[InstalledModule]) -> tuple[Module, ...]:
    """What each module says becomes of its tables. ValueError, naming the module, for a
    `MADE_UP` that isn't one, or that names a table which isn't the module's."""
    found = []
    for module in installed:
        tables = frozenset(str(name) for name in module.manifest.raw.get("tables") or ())
        hooks = module.manifest.raw.get("data_hooks") or {}
        about = isinstance(hooks, dict) and (bool(hooks.get("export")) or bool(hooks.get("delete")))
        said = None if module.made_up is None else _checked(module.id, tables, module.made_up)
        found.append(Module(module.id, tables, said, about))
    return tuple(found)


def install(modules: Iterable[Module]) -> None:
    """Called by `kernel.app.assemble` with `build`'s answer."""
    global _modules
    _modules = tuple(modules)


# --- the plan --------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Change:
    """One table's people made up: its statement, and the values that names."""

    table: str
    sql: str
    values: Mapping[str, Any]


@dataclass(frozen=True)
class Plan:
    """What becomes of a database, settled before a row of it is read."""

    #: The tables that come along with no rows, each `(schema, table)`.
    emptied: tuple[tuple[str, str], ...]
    #: Those of them nobody says anything of, by name.
    unsaid: tuple[str, ...]
    changes: tuple[_Change, ...]
    #: The columns that hold an address, and every one that's kept and could hold words:
    #: each `(table, column)`, quoted.
    addresses: tuple[tuple[str, str], ...]
    words: tuple[tuple[str, str], ...]


#: What needs no naming: Postgres's ids, numbers, dates and switches.
_SAFE: Final = _each(
    "uuid bool int2 int4 int8 numeric float4 float8 date time timetz timestamp timestamptz "
    "interval oid regconfig"
)
_TEXT: Final = ("text", "varchar", "bpchar")
#: What's read for an address somebody left in the words that are kept.
_READABLE: Final = (*_TEXT, "_text", "_varchar", "json", "jsonb")

_COLUMNS = """
SELECT n.nspname, c.relname, a.attname, t.typname, NOT a.attnotnull,
       a.attgenerated <> '' OR t.typtype = 'e' OR t.typname = ANY(CAST(:safe AS text[]))
  FROM pg_catalog.pg_class c
  JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
  LEFT JOIN pg_catalog.pg_attribute a
    ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
  LEFT JOIN pg_catalog.pg_type t ON t.oid = a.atttypid
 WHERE c.relkind = 'r' AND c.relpersistence <> 't'
   AND n.nspname <> 'information_schema' AND n.nspname !~ '^pg_'
   AND NOT EXISTS (
       SELECT 1 FROM pg_catalog.pg_depend d
        WHERE d.classid = 'pg_catalog.pg_class'::regclass
          AND d.objid = c.oid AND d.deptype = 'e')
 ORDER BY n.nspname, c.relname, a.attnum
"""
#: Each table that points at another, as Postgres keeps it true.
_POINTERS = """
SELECT fn.nspname, f.relname, tn.nspname, t.relname
  FROM pg_catalog.pg_constraint k
  JOIN pg_catalog.pg_class f ON f.oid = k.conrelid
  JOIN pg_catalog.pg_namespace fn ON fn.oid = f.relnamespace
  JOIN pg_catalog.pg_class t ON t.oid = k.confrelid
  JOIN pg_catalog.pg_namespace tn ON tn.oid = t.relnamespace
 WHERE k.contype = 'f'
 ORDER BY 1, 2, 3, 4
"""


async def _tables(
    db: AsyncConnection | AsyncSession,
) -> dict[tuple[str, str], list[_Column]]:
    found: dict[tuple[str, str], list[_Column]] = {}
    for schema, table, name, kind, nullable, safe in (
        await db.execute(text(_COLUMNS), {"safe": _SAFE})
    ).all():
        columns = found.setdefault((str(schema), str(table)), [])
        if name is not None:
            columns.append(_Column(str(name), str(kind), bool(nullable), bool(safe)))
    return found


def _change(
    owner: str, table: str, columns: list[_Column], said: Mapping[str, StandIn]
) -> _Change | None:
    """The statement that makes the people in `table` up; None when all of it is kept."""
    there = {column.name: column for column in columns}
    if gone := sorted(set(said) - set(there)):
        raise Unsure(f"{owner} says what becomes of {table}.{gone[0]}, which isn't there.")
    sets: list[str] = []
    values: dict[str, Any] = {}
    for column in columns:
        stand_in = said.get(column.name)
        where = f"{table}.{column.name}"
        if stand_in is None:
            if column.safe:
                continue
            raise Unsure(
                f"{owner} doesn't say what becomes of {where}, which could hold somebody's "
                "words. Its privacy.py's MADE_UP has to name it (kernel.made_up)."
            )
        if stand_in.make is None:
            continue
        if stand_in.words_only and column.type not in _TEXT:
            raise Unsure(f"{owner} gives {where} a stand-in for words, and it's {column.type}.")
        if stand_in.nulls and not column.nullable:
            raise Unsure(f"{owner} takes {where} away, and it can't be empty.")
        if missing := sorted(set(stand_in.reads) - set(there)):
            raise Unsure(f"{owner}'s {where} goes by {missing[0]}, which isn't there.")
        sets.append(f"{column.sql} = {stand_in.make(column)}")
        values.update(stand_in.values)
    if not sets:
        return None
    # The names are the catalog's own, quoted; the values all go as parameters.
    return _Change(table, f"UPDATE {_quoted(table)} SET {', '.join(sets)}", values)  # noqa: S608


async def plan(db: AsyncConnection | AsyncSession) -> Plan:
    """What becomes of the database `db` is connected to, by what the kernel and the
    installed modules say. Reads its tables' shapes, and no row. `Unsure` when something
    in it isn't settled, before anything is copied."""
    tables = await _tables(db)
    said: dict[str, tuple[str, Table]] = {name: ("The kernel", its) for name, its in KERNEL.items()}
    as_it_is: set[str] = set()
    for module in _modules:
        if module.made_up is not None:
            said |= {name: (module.id, its) for name, its in module.made_up.items()}
        elif not module.about_people:
            as_it_is |= module.tables
    emptied, unsaid, changes, addresses, words = [], [], [], [], []
    for (schema, table), columns in tables.items():
        owner, its = said.get(table, ("", EMPTIED)) if schema == "public" else ("", EMPTIED)
        if schema == "public" and table in as_it_is:
            its = {column.name: KEEP for column in columns if not column.safe}
        if its is EMPTIED:
            emptied.append((schema, table))
            if not owner:
                unsaid.append(table if schema == "public" else f"{schema}.{table}")
            continue
        assert isinstance(its, Mapping)  # noqa: S101 (EMPTIED is the one that isn't)
        if (change := _change(owner, table, columns, its)) is not None:
            changes.append(change)
        for column in columns:
            where = (_quoted(table), column.sql)
            if its.get(column.name) is EMAIL:
                addresses.append(where)
            elif its.get(column.name) is KEEP and column.type in _READABLE:
                words.append(where)
    gone = set(emptied)
    for schema, table, to_schema, to in (await db.execute(text(_POINTERS))).all():
        if (schema, table) not in gone and (to_schema, to) in gone:
            raise Unsure(
                f"{table} points at {to}, which would come along empty. Whichever module's "
                "they are has to say what becomes of both (kernel.made_up)."
            )
    return Plan(tuple(emptied), tuple(unsaid), tuple(changes), tuple(addresses), tuple(words))


# --- doing it --------------------------------------------------------------------------------


@dataclass(frozen=True)
class Done:
    """What `make` did, in counts, for the words the command prints."""

    accounts: int
    #: Rows changed, by table.
    rows: Mapping[str, int]
    #: The settings whose saved keys were taken out, by their module.
    secrets: tuple[str, ...]
    #: Where the site's own words still hold a real person's address, and in how many rows:
    #: `{"pages_page.body": 2}`.
    left: Mapping[str, int]


#: An address as it stands in words.
_ADDRESS: Final = r"[a-z0-9._%+'-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+"


async def _remember(db: AsyncSession, found: Plan, owner: str) -> None:
    """Every real address, kept until the transaction ends, for `_left`."""
    await db.execute(text("CREATE TEMPORARY TABLE mf_real (address text) ON COMMIT DROP"))
    for table, column in found.addresses:
        await db.execute(
            text(
                f"INSERT INTO mf_real SELECT DISTINCT lower(btrim({column})) FROM {table} "  # noqa: S608
                f"WHERE {column} LIKE '%@%' AND lower(btrim({column})) <> :owner"
            ),
            {"owner": owner},
        )


async def _left(db: AsyncSession, found: Plan) -> dict[str, int]:
    await db.execute(text("CREATE INDEX ON mf_real (address)"))
    left = {}
    for table, column in found.words:
        words = f"CAST(own.{column} AS text)"
        rows = await db.scalar(
            text(
                f"SELECT count(*) FROM {table} AS own WHERE {words} LIKE '%@%' AND EXISTS ("  # noqa: S608
                f"SELECT 1 FROM regexp_matches(lower({words}), CAST(:address AS text), 'g') said "
                "JOIN mf_real ON mf_real.address = said[1])"
            ),
            {"address": _ADDRESS},
        )
        if rows:
            left[f"{table}.{column}".replace('"', "")] = int(rows)
    return left


async def _without_secrets(db: AsyncSession) -> tuple[str, ...]:
    """Every key and password an owner saved, gone: the copy has none of the site's. A
    section no installed module has goes whole, since nobody can say what's in it."""
    from kernel.settings import secret_fields, settings

    known = settings.models
    await db.execute(
        text("DELETE FROM kernel_setting WHERE NOT module_id = ANY(CAST(:known AS text[]))"),
        {"known": list(known)},
    )
    await db.execute(
        text(
            "DELETE FROM kernel_setting_version WHERE NOT module_id = ANY(CAST(:known AS text[]))"
        ),
        {"known": list(known)},
    )
    cleared = []
    for module_id, model in sorted(known.items()):
        names = sorted(secret_fields(model))
        if not names:
            continue
        had = await db.scalar(
            text(
                'UPDATE kernel_setting SET "values" = "values" - CAST(:names AS text[]) '
                'WHERE module_id = :id AND "values" ?| CAST(:names AS text[]) RETURNING 1'
            ),
            {"id": module_id, "names": names},
        )
        if had:
            cleared.append(module_id)
    return tuple(cleared)


async def _own(db: AsyncSession, address: str) -> None:
    """The site's owner of longest standing, given `address`, and it alone is real."""
    who = await db.scalar(
        select(User.id)
        .join(UserRole, UserRole.user_id == User.id)
        .where(UserRole.role_id == "owner", User.status == "active")
        .order_by(User.created_at, User.id)
        .limit(1)
    )
    if who is None:
        raise Unsure("The site has no owner yet, so nobody could get into a copy of it.")
    await db.execute(
        update(User)
        .where(User.id == who)
        .values(email=address.strip(), email_normal=normal_email(address))
        .execution_options(synchronize_session=False)
    )


async def make(
    db: AsyncSession,
    found: Plan,
    *,
    owner: str,
    of: str,
    buckets: Iterable[str] = (),
    made_at: datetime | None = None,
) -> Done:
    """Makes the database `db` is on a test copy of the site at `of`, in the caller's
    transaction: everyone in it made up, the saved keys gone, the copy's mark written
    (`kernel.copies`), and search waiting to be made again. Its owner signs in as `owner`.

    For a copy whose `found.emptied` tables are empty already, and never for a live
    site's own database: nothing here can be undone."""
    from kernel import jobs

    await db.execute(text("SET LOCAL statement_timeout = 0"))
    await _remember(db, found, normal_email(owner))
    salt, rows = secrets.token_hex(32), {}
    for change in found.changes:
        changed = await db.execute(text(change.sql), {"salt": salt, **change.values})
        rows[change.table] = int(getattr(changed, "rowcount", 0) or 0)
    keys = await _without_secrets(db)
    await _own(db, owner)
    left = await _left(db, found)
    db.add(CopyMark(of=of, made_at=made_at or clock.now(), buckets=sorted(buckets)))
    await jobs.enqueue(db, "kernel.search_reindex", {})
    accounts = await db.scalar(select(func.count()).select_from(User)) or 0
    return Done(accounts, rows, keys, left)
