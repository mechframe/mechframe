"""How a copy is sealed (`dev plans/contracts/backups.md` §2, step 3; decision 0127).

Everything the module sends to the second store is encrypted here first, with
AES-256-GCM, under a key made for that one object from `BACKUPS_KEY` and a
random salt of its own (HKDF-SHA256). The format, once and for all:

    MFBKUP1\\n              8 bytes
    salt                   32 bytes
    key check              16 bytes: tells a wrong key before anything is opened
    then frames, each:
      number               8 bytes, from 0
      last                 1 byte, 1 on the last frame and 0 on every other
      length               4 bytes, of what follows
      sealed               up to 1 MiB of the content, and GCM's 16 bytes

A frame's number and whether it's the last make its nonce, and the start of
the object, its `context` and the frame's own 13 bytes are sealed in with it.
So a copy cut short has no last frame, one with frames moved or dropped has a
number out of turn, and one changed anywhere, or put in another's place, fails
its frame: each is refused in its own words, and nothing of a frame is handed
on before the frame has passed.

`Sealer` and `Opener` take a piece at a time, so a file of any size is copied
holding only the piece in hand. They're plain and synchronous: whoever copies
runs them on a worker thread.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import secrets
import struct

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

KEY_BYTES = 32
MAGIC = b"MFBKUP1\n"
SALT_BYTES = 32
CHECK_BYTES = 16
HEAD_BYTES = len(MAGIC) + SALT_BYTES + CHECK_BYTES
CHUNK = 1024 * 1024
TAG_BYTES = 16
_FRAME = struct.Struct(">QBI")


class SealError(Exception):
    """A copy that can't be opened. `words` says why, for a person."""

    words = "This copy can't be opened."

    def __init__(self) -> None:
        super().__init__(self.words)


class NotSealed(SealError):
    words = "This isn't one of this module's copies: it doesn't start like one."


class WrongKey(SealError):
    words = "This copy was made with another BACKUPS_KEY: use the key the site had that day."


class CutShort(SealError):
    words = "This copy is cut short: its end is missing."


class OutOfOrder(SealError):
    words = "This copy's parts are missing or out of order."


class Changed(SealError):
    words = "This copy was changed after it was made, or damaged."


def new_key() -> str:
    """A key for `BACKUPS_KEY`: 32 random bytes, as text."""
    return base64.urlsafe_b64encode(secrets.token_bytes(KEY_BYTES)).decode("ascii")


def read_key(text: str) -> bytes:
    """The 32 bytes `new_key` wrote as text. ValueError for anything else,
    saying nothing of what it was."""
    try:
        key = base64.b64decode(text.strip().encode("ascii"), altchars=b"-_", validate=True)
    except (UnicodeEncodeError, binascii.Error):
        key = b""
    if len(key) != KEY_BYTES:
        raise ValueError("BACKUPS_KEY isn't a key that `python -m backups key` made.")
    return key


def derive(key: bytes, purpose: str, *, salt: bytes = b"") -> bytes:
    """A key of its own for `purpose`, so none is used for two things."""
    info = b"mechframe-backups 1 " + purpose.encode("ascii")
    return HKDF(algorithm=SHA256(), length=KEY_BYTES, salt=salt or None, info=info).derive(key)


def fingerprint(key: bytes) -> str:
    """Sixteen characters that name a key and give nothing of it away. Each
    key's copies have a folder of their own, so a new key starts afresh."""
    return derive(key, "fingerprint").hex()[:16]


def sign(key: bytes, purpose: str, data: bytes) -> str:
    """`data`'s signature under the key, as hex."""
    return hmac.new(derive(key, purpose), data, hashlib.sha256).hexdigest()


def signed(key: bytes, purpose: str, data: bytes, signature: str) -> bool:
    return hmac.compare_digest(
        sign(key, purpose, data).encode("ascii"), signature.encode("ascii", "replace")
    )


def _nonce(number: int, last: bool) -> bytes:
    return number.to_bytes(11, "big") + bytes([last])


def _check(key: bytes, salt: bytes) -> bytes:
    return derive(key, "check", salt=salt)[:CHECK_BYTES]


class Sealer:
    """Seals one object. Send `update`'s answers in order, then `finish`'s."""

    def __init__(self, key: bytes, context: str) -> None:
        salt = secrets.token_bytes(SALT_BYTES)
        self._head = MAGIC + salt + _check(key, salt)
        self._bound = self._head + context.encode("utf-8")
        self._cipher = AESGCM(derive(key, "seal", salt=salt))
        self._held = bytearray()
        self._number = 0

    def _frame(self, data: bytes, *, last: bool) -> bytes:
        top = _FRAME.pack(self._number, last, len(data) + TAG_BYTES)
        sealed = self._cipher.encrypt(_nonce(self._number, last), data, self._bound + top)
        start = self._head if self._number == 0 else b""
        self._number += 1
        return start + top + sealed

    def update(self, data: bytes) -> bytes:
        """What's ready to send of the content so far: whole frames, one held
        back, since only `finish` knows which is the last."""
        self._held += data
        ready = (len(self._held) - 1) // CHUNK if self._held else 0
        made = []
        for at in range(ready):
            made.append(
                self._frame(
                    bytes(memoryview(self._held)[at * CHUNK : (at + 1) * CHUNK]), last=False
                )
            )
        if ready:
            del self._held[: ready * CHUNK]
        return b"".join(made)

    def finish(self) -> bytes:
        """The last frame. Content of nothing at all is one empty frame."""
        rest = bytes(self._held)
        self._held.clear()
        return self._frame(rest, last=True)


class Opener:
    """Opens one object, a piece at a time: `update` answers the content that
    has passed, and `finish` raises if the end never came."""

    def __init__(self, key: bytes, context: str) -> None:
        self._key = key
        self._context = context.encode("utf-8")
        self._held = bytearray()
        self._cipher: AESGCM | None = None
        self._bound = b""
        self._number = 0
        self._done = False

    def _start(self) -> bool:
        if len(self._held) < HEAD_BYTES:
            return False
        head = bytes(self._held[:HEAD_BYTES])
        if not head.startswith(MAGIC):
            raise NotSealed
        salt = head[len(MAGIC) : len(MAGIC) + SALT_BYTES]
        if not hmac.compare_digest(_check(self._key, salt), head[-CHECK_BYTES:]):
            raise WrongKey
        del self._held[:HEAD_BYTES]
        self._bound = head + self._context
        self._cipher = AESGCM(derive(self._key, "seal", salt=salt))
        return True

    def update(self, data: bytes) -> bytes:
        self._held += data
        if self._cipher is None and not self._start():
            return b""
        assert self._cipher is not None  # noqa: S101 (`_start` made it)
        opened = []
        at = 0
        while len(self._held) - at >= _FRAME.size:
            if self._done:
                break
            top = bytes(self._held[at : at + _FRAME.size])
            number, last, length = _FRAME.unpack(top)
            if last > 1 or not TAG_BYTES <= length <= CHUNK + TAG_BYTES:
                raise Changed
            if number != self._number:
                raise OutOfOrder
            end = at + _FRAME.size + length
            if len(self._held) < end:
                break
            sealed = bytes(memoryview(self._held)[at + _FRAME.size : end])
            try:
                opened.append(
                    self._cipher.decrypt(_nonce(number, bool(last)), sealed, self._bound + top)
                )
            except InvalidTag:
                raise Changed from None
            at = end
            self._number += 1
            self._done = bool(last)
        if at:
            del self._held[:at]
        if self._done and self._held:
            raise Changed  # something was added after the end
        return b"".join(opened)

    def finish(self) -> None:
        if self._cipher is None and not MAGIC.startswith(bytes(self._held[: len(MAGIC)])):
            raise NotSealed
        if not self._done:
            raise CutShort


def seal_all(key: bytes, context: str, data: bytes) -> bytes:
    """`data` sealed whole: for something small."""
    sealer = Sealer(key, context)
    return sealer.update(data) + sealer.finish()


def open_all(key: bytes, context: str, sealed: bytes) -> bytes:
    """What `seal_all` was given."""
    opener = Opener(key, context)
    data = opener.update(sealed)
    opener.finish()
    return data
