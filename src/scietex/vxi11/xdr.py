"""Minimal XDR codec for the ONC RPC and VXI-11 wire formats.

XDR (RFC 4506) is a big-endian, four-byte-aligned encoding. Only the subset the
VXI-11 protocol needs is implemented: unsigned and signed 32-bit integers,
booleans, variable-length opaque data and strings. Every value occupies a
multiple of four bytes, so a variable-length item is padded with zero bytes to
the next four-byte boundary.

The standard library ``xdrlib`` module was removed in Python 3.13, so this
module carries its own packer and unpacker. It has no dependency beyond
``struct`` and works on every supported Python version.

Classes:
    Packer: Accumulates XDR-encoded values into a byte buffer.
    Unpacker: Reads XDR-encoded values from a byte buffer.

Exports:
    Packer: The XDR encoder.
    Unpacker: The XDR decoder.
"""

from __future__ import annotations

import struct
from typing import Final

_UINT: Final = struct.Struct(">I")
_INT: Final = struct.Struct(">i")


def _pad(length: int) -> int:
    """Return the number of zero bytes needed to reach a four-byte boundary."""
    return (-length) % 4


class Packer:
    """Accumulate XDR-encoded values into a byte buffer."""

    def __init__(self) -> None:
        self._buffer = bytearray()

    def reset(self) -> None:
        """Discard everything packed so far."""
        self._buffer.clear()

    def get_buf(self) -> bytes:
        """Return the packed bytes."""
        return bytes(self._buffer)

    def pack_uint(self, value: int) -> None:
        """Pack an unsigned 32-bit integer."""
        self._buffer += _UINT.pack(value)

    def pack_int(self, value: int) -> None:
        """Pack a signed 32-bit integer."""
        self._buffer += _INT.pack(value)

    def pack_bool(self, value: bool) -> None:
        """Pack a boolean as an unsigned 32-bit integer, 0 or 1."""
        self._buffer += _UINT.pack(1 if value else 0)

    def pack_opaque(self, data: bytes) -> None:
        """Pack variable-length opaque data with its length prefix and padding."""
        self._buffer += _UINT.pack(len(data))
        self._buffer += data
        self._buffer += b"\x00" * _pad(len(data))

    def pack_string(self, text: str) -> None:
        """Pack a UTF-8 string as variable-length opaque data."""
        self.pack_opaque(text.encode("utf-8"))


class Unpacker:
    """Read XDR-encoded values from a byte buffer."""

    def __init__(self, data: bytes = b"") -> None:
        self._data = data
        self._offset = 0

    def reset(self, data: bytes) -> None:
        """Replace the buffer and rewind to its start."""
        self._data = data
        self._offset = 0

    @property
    def offset(self) -> int:
        """The number of bytes consumed so far."""
        return self._offset

    def done(self) -> None:
        """Raise when bytes remain unread after the last value."""
        if self._offset != len(self._data):
            raise ValueError(
                f"{len(self._data) - self._offset} trailing bytes after the "
                "last XDR value"
            )

    def _take(self, size: int) -> bytes:
        """Return the next ``size`` bytes or raise when the buffer is short."""
        end = self._offset + size
        if end > len(self._data):
            raise ValueError(
                f"XDR buffer is {len(self._data)} bytes, need {end} at offset "
                f"{self._offset}"
            )
        chunk = self._data[self._offset : end]
        self._offset = end
        return chunk

    def unpack_uint(self) -> int:
        """Unpack an unsigned 32-bit integer."""
        return _UINT.unpack(self._take(4))[0]

    def unpack_int(self) -> int:
        """Unpack a signed 32-bit integer."""
        return _INT.unpack(self._take(4))[0]

    def unpack_bool(self) -> bool:
        """Unpack a boolean; any non-zero value is true."""
        return self.unpack_uint() != 0

    def unpack_opaque(self) -> bytes:
        """Unpack variable-length opaque data, dropping its padding."""
        length = self.unpack_uint()
        data = self._take(length)
        self._take(_pad(length))
        return data

    def unpack_string(self) -> str:
        """Unpack a UTF-8 string."""
        return self.unpack_opaque().decode("utf-8")
