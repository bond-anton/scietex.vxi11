"""Tests for RFC 5531 record marking."""

import asyncio

import pytest

try:
    from src.scietex.vxi11.record import (
        LAST_FRAGMENT,
        encode_record,
        read_record,
    )
except ImportError:
    from scietex.vxi11.record import LAST_FRAGMENT, encode_record, read_record


def test_encode_record_sets_the_last_fragment_bit() -> None:
    framed = encode_record(b"abc")
    assert framed == b"\x80\x00\x00\x03abc"


def test_encode_record_of_empty_payload() -> None:
    assert encode_record(b"") == b"\x80\x00\x00\x00"


def _reader(data: bytes) -> asyncio.StreamReader:
    reader = asyncio.StreamReader()
    reader.feed_data(data)
    reader.feed_eof()
    return reader


@pytest.mark.asyncio
async def test_read_record_returns_the_payload() -> None:
    record = await read_record(_reader(encode_record(b"hello")))
    assert record == b"hello"


@pytest.mark.asyncio
async def test_read_record_joins_fragments() -> None:
    first = (0x00000003).to_bytes(4, "big") + b"abc"
    last = (LAST_FRAGMENT | 3).to_bytes(4, "big") + b"def"
    record = await read_record(_reader(first + last))
    assert record == b"abcdef"


@pytest.mark.asyncio
async def test_read_record_rejects_an_oversized_record() -> None:
    with pytest.raises(ValueError, match="exceeds"):
        await read_record(_reader(encode_record(b"abcdef")), max_bytes=4)


@pytest.mark.asyncio
async def test_read_record_raises_on_eof() -> None:
    with pytest.raises(asyncio.IncompleteReadError):
        await read_record(_reader(b"\x80\x00"))
