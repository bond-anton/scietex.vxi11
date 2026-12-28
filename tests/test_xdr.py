"""Tests for the XDR codec."""

import pytest

try:
    from src.scietex.vxi11.xdr import Packer, Unpacker
except ImportError:
    from scietex.vxi11.xdr import Packer, Unpacker


def test_pack_uint_is_big_endian() -> None:
    packer = Packer()
    packer.pack_uint(0x01020304)
    assert packer.get_buf() == b"\x01\x02\x03\x04"


def test_pack_int_keeps_the_sign() -> None:
    packer = Packer()
    packer.pack_int(-1)
    assert packer.get_buf() == b"\xff\xff\xff\xff"


def test_pack_bool_is_zero_or_one() -> None:
    packer = Packer()
    packer.pack_bool(True)
    packer.pack_bool(False)
    assert packer.get_buf() == b"\x00\x00\x00\x01\x00\x00\x00\x00"


def test_pack_opaque_pads_to_four_bytes() -> None:
    packer = Packer()
    packer.pack_opaque(b"abc")
    assert packer.get_buf() == b"\x00\x00\x00\x03abc\x00"


def test_pack_opaque_without_padding() -> None:
    packer = Packer()
    packer.pack_opaque(b"abcd")
    assert packer.get_buf() == b"\x00\x00\x00\x04abcd"


def test_pack_string_encodes_utf8() -> None:
    packer = Packer()
    packer.pack_string("inst0")
    assert packer.get_buf() == b"\x00\x00\x00\x05inst0\x00\x00\x00"


def test_round_trip_every_type() -> None:
    packer = Packer()
    packer.pack_uint(7)
    packer.pack_int(-7)
    packer.pack_bool(True)
    packer.pack_opaque(b"xy")
    packer.pack_string("hello")

    unpacker = Unpacker(packer.get_buf())
    assert unpacker.unpack_uint() == 7
    assert unpacker.unpack_int() == -7
    assert unpacker.unpack_bool() is True
    assert unpacker.unpack_opaque() == b"xy"
    assert unpacker.unpack_string() == "hello"
    unpacker.done()


def test_reset_rewinds_the_buffer() -> None:
    unpacker = Unpacker(b"\x00\x00\x00\x01")
    assert unpacker.unpack_uint() == 1
    unpacker.reset(b"\x00\x00\x00\x02")
    assert unpacker.unpack_uint() == 2


def test_done_rejects_trailing_bytes() -> None:
    unpacker = Unpacker(b"\x00\x00\x00\x01\x00")
    unpacker.unpack_uint()
    with pytest.raises(ValueError, match="trailing"):
        unpacker.done()


def test_unpack_short_buffer_raises() -> None:
    unpacker = Unpacker(b"\x00\x00")
    with pytest.raises(ValueError, match="XDR buffer"):
        unpacker.unpack_uint()


def test_unpack_opaque_short_buffer_raises() -> None:
    unpacker = Unpacker(b"\x00\x00\x00\x04ab")
    with pytest.raises(ValueError, match="XDR buffer"):
        unpacker.unpack_opaque()


def test_packer_reset_clears_the_buffer() -> None:
    packer = Packer()
    packer.pack_uint(1)
    packer.reset()
    assert packer.get_buf() == b""
