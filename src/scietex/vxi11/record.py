"""RFC 5531 record marking for ONC RPC over TCP.

A TCP stream carries no message boundaries, so ONC RPC frames each record with
a four-byte header: the high bit marks the last fragment of the record and the
low 31 bits give the fragment length. A record may span several fragments; the
receiver concatenates them until it sees the last-fragment bit.

Functions:
    encode_record: Frame one record as a single last fragment.
    read_record: Read one complete record from an asyncio stream.
"""

from __future__ import annotations

import asyncio
from typing import Final

LAST_FRAGMENT: Final = 0x80000000
"""High bit of the fragment header marking the final fragment of a record."""

LENGTH_MASK: Final = 0x7FFFFFFF
"""Low 31 bits of the fragment header carrying the fragment length."""

MAX_RECORD_BYTES: Final = 16 * 1024 * 1024
"""Largest record accepted, in bytes, to bound a hostile or broken peer."""


def encode_record(payload: bytes) -> bytes:
    """Frame ``payload`` as one record in a single last fragment."""
    header = (LAST_FRAGMENT | len(payload)).to_bytes(4, "big")
    return header + payload


async def read_record(
    reader: asyncio.StreamReader, *, max_bytes: int = MAX_RECORD_BYTES
) -> bytes:
    """
    Read one complete record from ``reader``.

    Fragments are concatenated until the last-fragment bit is set. A record
    longer than ``max_bytes`` is rejected rather than buffered without bound.

    Args:
        reader: The stream to read from.
        max_bytes: Largest accepted record length, in bytes.

    Returns:
        bytes: The record payload without its fragment headers.

    Raises:
        EOFError: The stream ended before a complete record arrived.
        ValueError: The record exceeds ``max_bytes``.
    """
    chunks: list[bytes] = []
    total = 0
    while True:
        header = await reader.readexactly(4)
        word = int.from_bytes(header, "big")
        last = bool(word & LAST_FRAGMENT)
        length = word & LENGTH_MASK
        total += length
        if total > max_bytes:
            raise ValueError(
                f"record of {total} bytes exceeds the {max_bytes}-byte limit"
            )
        if length:
            chunks.append(await reader.readexactly(length))
        if last:
            return b"".join(chunks)
