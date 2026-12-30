"""How a copy is sealed (contract §7): one cut short, reordered, changed by a
byte or opened with another key is refused, each in its own words."""

from __future__ import annotations

import secrets

import pytest
from backups import seal

KEY = secrets.token_bytes(32)
WHERE = "20291229T081500Z-1a2b3c4d/database"
FRAME = 13


def _frames(sealed: bytes) -> list[bytes]:
    """The object's frames, found by the lengths they carry."""
    at, found = seal.HEAD_BYTES, []
    while at < len(sealed):
        length = int.from_bytes(sealed[at + 9 : at + FRAME], "big")
        found.append(sealed[at : at + FRAME + length])
        at += FRAME + length
    return found


def _refused(sealed: bytes, *, key: bytes = KEY, context: str = WHERE) -> str:
    with pytest.raises(seal.SealError) as refusal:
        seal.open_all(key, context, sealed)
    return str(refusal.value)


@pytest.mark.parametrize(
    "size", [0, 1, seal.CHUNK - 1, seal.CHUNK, seal.CHUNK + 1, 3 * seal.CHUNK, 3 * seal.CHUNK + 7]
)
def test_what_is_sealed_opens_the_same(size: int) -> None:
    data = secrets.token_bytes(size)
    sealed = seal.seal_all(KEY, WHERE, data)
    assert seal.open_all(KEY, WHERE, sealed) == data
    if size > 64:
        assert data[:64] not in sealed


def test_pieces_of_any_size_seal_and_open_the_same() -> None:
    data = secrets.token_bytes(2 * seal.CHUNK + 12_345)
    sealer = seal.Sealer(KEY, WHERE)
    sealed = b"".join(sealer.update(data[at : at + 70_001]) for at in range(0, len(data), 70_001))
    sealed += sealer.finish()
    opener = seal.Opener(KEY, WHERE)
    opened = b"".join(opener.update(sealed[at : at + 999]) for at in range(0, len(sealed), 999))
    opener.finish()
    assert opened == data


def test_the_same_content_never_seals_the_same_twice() -> None:
    assert seal.seal_all(KEY, WHERE, b"words") != seal.seal_all(KEY, WHERE, b"words")


def test_a_copy_cut_short_is_refused_wherever_it_ends() -> None:
    sealed = seal.seal_all(KEY, WHERE, secrets.token_bytes(3 * seal.CHUNK))
    frames = _frames(sealed)
    assert len(frames) == 3
    whole_frames = sealed[: -len(frames[-1])]
    for cut in (whole_frames, sealed[:-1], sealed[: seal.HEAD_BYTES], sealed[:20], b""):
        assert _refused(cut) == seal.CutShort.words


def test_a_copy_with_parts_moved_dropped_or_repeated_is_refused() -> None:
    sealed = seal.seal_all(KEY, WHERE, secrets.token_bytes(4 * seal.CHUNK))
    head, (first, second, third, last) = sealed[: seal.HEAD_BYTES], _frames(sealed)
    for order in (
        [second, first, third, last],
        [first, third, last],
        [first, first, second, third, last],
        [last],
    ):
        assert _refused(head + b"".join(order)) == seal.OutOfOrder.words


def test_a_part_renumbered_or_marked_last_by_hand_is_refused() -> None:
    sealed = seal.seal_all(KEY, WHERE, secrets.token_bytes(3 * seal.CHUNK))
    head, (first, second, _) = sealed[: seal.HEAD_BYTES], _frames(sealed)
    renumbered = first[:7] + b"\x00" + second[8:]
    assert _refused(head + renumbered) == seal.Changed.words
    ended_early = second[:8] + b"\x01" + second[9:]
    assert _refused(head + first + ended_early) == seal.Changed.words


def test_a_copy_changed_by_one_byte_is_refused_wherever_the_byte_is() -> None:
    sealed = seal.seal_all(KEY, WHERE, b"a hundred bytes or so of content " * 3)
    for at in range(len(sealed)):
        changed = sealed[:at] + bytes([sealed[at] ^ 1]) + sealed[at + 1 :]
        words = _refused(changed)
        if at < len(seal.MAGIC):
            assert words == seal.NotSealed.words
        elif at < seal.HEAD_BYTES:
            assert words == seal.WrongKey.words  # the salt or the check: the key no longer fits
        else:
            assert words in {seal.Changed.words, seal.OutOfOrder.words, seal.CutShort.words}


def test_something_added_after_the_end_is_refused() -> None:
    sealed = seal.seal_all(KEY, WHERE, b"content")
    assert _refused(sealed + b"x") == seal.Changed.words
    assert _refused(sealed + _frames(sealed)[0]) == seal.Changed.words


def test_another_key_is_named_as_the_reason() -> None:
    sealed = seal.seal_all(KEY, WHERE, b"content")
    assert _refused(sealed, key=secrets.token_bytes(32)) == seal.WrongKey.words


def test_a_copy_put_in_another_ones_place_is_refused() -> None:
    sealed = seal.seal_all(KEY, WHERE, b"content")
    assert _refused(sealed, context="20291230T081500Z-5e6f7a8b/database") == seal.Changed.words


def test_something_else_in_the_store_is_not_taken_for_a_copy() -> None:
    assert _refused(b"<html>not a copy at all, but a page</html>" * 4) == seal.NotSealed.words
    assert _refused(b"<html>") == seal.NotSealed.words


def test_a_key_is_32_random_bytes_as_text() -> None:
    made = seal.new_key()
    assert len(seal.read_key(made)) == 32
    assert seal.read_key(f"  {made}\n") == seal.read_key(made)
    assert made != seal.new_key()


@pytest.mark.parametrize("text", ["", "change-me", "é" * 44, "A" * 40, "A" * 44 + "=", "%" * 44])
def test_a_key_of_another_shape_is_refused_without_repeating_it(text: str) -> None:
    with pytest.raises(ValueError, match="python -m backups key") as refusal:
        seal.read_key(text)
    assert not text or text not in str(refusal.value)


def test_a_key_s_name_gives_nothing_away_and_never_changes() -> None:
    zeros = bytes(32)
    assert seal.fingerprint(zeros) == seal.fingerprint(zeros) != seal.fingerprint(KEY)
    assert len(seal.fingerprint(KEY)) == 16
    # What's in the store is found by it, so it may never change.
    assert seal.fingerprint(zeros) == "3d87d77141d7d6b4"


def test_a_signature_is_the_key_s_and_the_purpose_s() -> None:
    made = seal.sign(KEY, "manifest", b"words")
    assert seal.signed(KEY, "manifest", b"words", made)
    assert not seal.signed(KEY, "manifest", b"other words", made)
    assert not seal.signed(KEY, "names", b"words", made)
    assert not seal.signed(secrets.token_bytes(32), "manifest", b"words", made)
    assert not seal.signed(KEY, "manifest", b"words", "é")
