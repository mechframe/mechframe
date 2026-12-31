"""Proof of a sale (decision 0153, hook 16; contract `dev plans/contracts/chargebacks.md`):
each module's `proof.py`'s `PROOF`, checked at the start and asked through
`kernel.proof.about` for the modules that are on, in id order. The provers
here are fakes; the database is the run's, for the savepoint one's own
database error rolls back to.
"""

from __future__ import annotations

import logging
import sys
import textwrap
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from kernel import proof
from kernel.modules import InstalledModule, Manifest, load_module

SALE = "shop.order:11111111-1111-4111-8111-111111111111"
PAID = datetime(2026, 12, 1, 9, 30, tzinfo=UTC)


def _module(module_id: str, prover: Any = None) -> InstalledModule:
    raw = {"id": module_id, "name": module_id.title(), "version": "0.1.0"}
    return InstalledModule(Manifest.from_dict(raw), proof=prover)


def _gives(answer: Any, asked: list[str] | None = None) -> Any:
    async def prover(db: AsyncSession, purpose: str) -> Any:
        if asked is not None:
            asked.append(purpose)
        if isinstance(answer, Exception):
            raise answer
        return answer

    return prover


class Switches:
    def __init__(self, *on: str) -> None:
        self.on_now = frozenset(on)

    async def on(self, db: Any, *, fresh: bool = False) -> frozenset[str]:
        return self.on_now


@contextmanager
def _asking(*modules: InstalledModule, on: tuple[str, ...] | None = None) -> Iterator[None]:
    """`modules` asked for a block, then whatever an app built earlier had."""
    before = (proof._provers, proof._switches)
    names = on if on is not None else tuple(each.id for each in modules)
    proof.install(proof.build(modules), Switches(*names))
    try:
        yield
    finally:
        proof.install(*before)


def test_only_the_modules_that_take_part_are_asked_in_id_order() -> None:
    found = proof.build(
        [_module("shop", _gives(None)), _module("blog"), _module("downloads", _gives(None))]
    )
    assert [module for module, _ in found] == ["downloads", "shop"]


@pytest.mark.parametrize("wrong", [lambda db, purpose: None, "proof", proof.Proof()])
def test_a_proof_that_isnt_async_def_stops_the_start(wrong: Any) -> None:
    with pytest.raises(ValueError, match=r"shop's proof\.py"):
        proof.build([_module("shop", wrong)])


def test_load_module_finds_proof_py(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    name = f"prover_{uuid.uuid4().hex[:8]}"
    package = tmp_path / name
    package.mkdir()
    (package / "__init__.py").write_text("")
    (package / "proof.py").write_text(textwrap.dedent("""
            from kernel import proof

            async def PROOF(db, purpose):
                return proof.Proof(sold=("One",))
            """))
    manifest = tmp_path / "module.json"
    manifest.write_text(f'{{"id": "{name.replace("_", "-")}", "name": "P", "version": "0.1.0"}}')
    monkeypatch.syspath_prepend(str(tmp_path))
    found = load_module(manifest)
    sys.modules.pop(name, None)
    sys.modules.pop(f"{name}.proof", None)
    assert [module for module, _ in proof.build([found])] == [found.id]


async def test_every_modules_part_comes_back_by_its_id(db: AsyncSession) -> None:
    asked: list[str] = []
    sold = proof.Proof(sold=("2 x Night Drive, Vinyl",), delivered=(proof.Fact("Paid", PAID),))
    used = proof.Proof(used=(proof.Fact("Mix.wav downloaded", PAID),))
    with _asking(_module("shop", _gives(sold, asked)), _module("downloads", _gives(used, asked))):
        found = await proof.about(db, SALE)
    assert found == proof.Given((("downloads", used), ("shop", sold)))
    assert asked == [SALE, SALE]


async def test_a_module_that_knows_nothing_of_the_sale_isnt_there(db: AsyncSession) -> None:
    with _asking(_module("shop", _gives(None))):
        assert await proof.about(db, "licensing.sale:1") == proof.Given()


async def test_a_module_thats_off_isnt_asked(db: AsyncSession) -> None:
    asked: list[str] = []
    with _asking(_module("shop", _gives(proof.Proof(), asked)), on=()):
        assert await proof.about(db, SALE) == proof.Given()
    assert asked == []


async def test_one_that_fails_is_named_and_the_rest_still_answer(
    db: AsyncSession, caplog: pytest.LogCaptureFixture
) -> None:
    async def divides(db: AsyncSession, purpose: str) -> proof.Proof:
        await db.execute(text("SELECT 1 / 0"))
        return proof.Proof()

    good = proof.Proof(sold=("One",))
    with (
        caplog.at_level(logging.WARNING, logger="kernel.proof"),
        _asking(
            _module("aa", divides),
            _module("bb", _gives(RuntimeError("ada@site.test"))),
            _module("cc", _gives({"sold": ["One"]})),
            _module("dd", _gives(good)),
        ),
    ):
        found = await proof.about(db, SALE)
        assert await db.scalar(text("SELECT 1")) == 1
    assert found == proof.Given((("dd", good),), ("aa", "bb", "cc"))
    assert "ada@site.test" not in caplog.text


async def test_whose_sale_it_is_comes_back_too(db: AsyncSession) -> None:
    ada = proof.Buyer(None, "ada@site.test")
    with _asking(_module("shop", _gives(proof.Proof(buyer=ada)))):
        assert (await proof.about(db, SALE)).proofs[0][1].buyer == ada


async def test_what_a_bank_would_never_read_is_cut(db: AsyncSession) -> None:
    long = proof.Proof(
        sold=("x" * 900,) * 300, used=tuple(proof.Fact("y" * 900, PAID) for _ in range(300))
    )
    with _asking(_module("shop", _gives(long))):
        found = (await proof.about(db, SALE)).proofs[0][1]
    assert (len(found.sold), len(found.sold[0])) == (proof.MAX_FACTS, proof.MAX_WORDS)
    assert (len(found.used), len(found.used[0].words)) == (proof.MAX_FACTS, proof.MAX_WORDS)
    assert found.used[0].at == PAID


@pytest.mark.parametrize("purpose", ["", "x" * 201])
async def test_a_purpose_payments_couldnt_keep_is_refused(db: AsyncSession, purpose: str) -> None:
    with pytest.raises(ValueError, match="purpose"):
        await proof.about(db, purpose)
