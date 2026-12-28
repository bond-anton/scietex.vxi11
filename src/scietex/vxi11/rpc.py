"""ONC RPC version 2 client over TCP.

The client speaks the subset of RFC 5531 that VXI-11 needs: a call message with
``AUTH_NULL`` credentials and verifier, and a reply message that is either
accepted (with a procedure-specific body) or denied. Every call is one record
on the stream and every reply is one record back.

The client is transport-agnostic: it takes an already-connected
:class:`asyncio.StreamReader` and :class:`asyncio.StreamWriter`, so the same
code serves the portmapper connection and the VXI-11 core channel.

Classes:
    RpcClient: One ONC RPC connection to a program on a host.

Exports:
    RpcClient: The ONC RPC client.
"""

from __future__ import annotations

import asyncio
from typing import Final

from .errors import RpcError
from .record import encode_record, read_record
from .xdr import Packer, Unpacker

RPC_VERSION: Final = 2
"""The only ONC RPC version this client speaks."""

CALL: Final = 0
REPLY: Final = 1

AUTH_NULL: Final = 0

MSG_ACCEPTED: Final = 0
MSG_DENIED: Final = 1

SUCCESS: Final = 0
PROG_UNAVAIL: Final = 1
PROG_MISMATCH: Final = 2
PROC_UNAVAIL: Final = 3
GARBAGE_ARGS: Final = 4

RPC_MISMATCH: Final = 0
AUTH_ERROR: Final = 1

_ACCEPT_STATUS: Final[dict[int, str]] = {
    PROG_UNAVAIL: "program unavailable",
    PROG_MISMATCH: "program version mismatch",
    PROC_UNAVAIL: "procedure unavailable",
    GARBAGE_ARGS: "garbage arguments",
}


class RpcClient:
    """
    One ONC RPC connection to a program on a host.

    Args:
        reader: The stream to read replies from.
        writer: The stream to write calls to.
        program: The RPC program number, such as ``0x0607AF`` for VXI-11 core.
        version: The RPC program version.
    """

    def __init__(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        program: int,
        version: int,
    ) -> None:
        self._reader = reader
        self._writer = writer
        self._program = program
        self._version = version
        self._xid = 0

    @property
    def program(self) -> int:
        """The RPC program number this client calls."""
        return self._program

    @property
    def version(self) -> int:
        """The RPC program version this client calls."""
        return self._version

    async def call(self, procedure: int, args: bytes = b"") -> bytes:
        """
        Invoke one procedure and return its reply body.

        Args:
            procedure: The procedure number within the program.
            args: The XDR-encoded procedure arguments.

        Returns:
            bytes: The XDR-encoded reply body after the RPC reply header.

        Raises:
            RpcError: The reply was denied, malformed or for another call.
            EOFError: The connection closed before a reply arrived.
        """
        self._xid += 1
        xid = self._xid
        packer = Packer()
        packer.pack_uint(xid)
        packer.pack_uint(CALL)
        packer.pack_uint(RPC_VERSION)
        packer.pack_uint(self._program)
        packer.pack_uint(self._version)
        packer.pack_uint(procedure)
        packer.pack_uint(AUTH_NULL)
        packer.pack_opaque(b"")
        packer.pack_uint(AUTH_NULL)
        packer.pack_opaque(b"")
        # The procedure arguments follow the call header verbatim; they are
        # already XDR-encoded, so they are not wrapped in an opaque length.
        self._writer.write(encode_record(packer.get_buf() + args))
        await self._writer.drain()
        record = await read_record(self._reader)
        return self._parse_reply(record, xid)

    def _parse_reply(self, record: bytes, xid: int) -> bytes:
        """Validate the reply header and return the procedure body."""
        unpacker = Unpacker(record)
        reply_xid = unpacker.unpack_uint()
        if reply_xid != xid:
            raise RpcError(f"reply xid {reply_xid} does not match call xid {xid}")
        message_type = unpacker.unpack_uint()
        if message_type != REPLY:
            raise RpcError(f"expected a REPLY message, got type {message_type}")
        status = unpacker.unpack_uint()
        if status == MSG_DENIED:
            self._raise_denied(unpacker)
        if status != MSG_ACCEPTED:
            raise RpcError(f"unknown reply status {status}")
        # The verifier is AUTH_NULL: a flavor and an empty opaque body.
        unpacker.unpack_uint()
        unpacker.unpack_opaque()
        accept_status = unpacker.unpack_uint()
        if accept_status != SUCCESS:
            reason = _ACCEPT_STATUS.get(accept_status, f"status {accept_status}")
            raise RpcError(f"call rejected: {reason}")
        return record[unpacker.offset :]

    def _raise_denied(self, unpacker: Unpacker) -> None:
        """Raise the denial reason carried by a MSG_DENIED reply."""
        reason = unpacker.unpack_uint()
        if reason == RPC_MISMATCH:
            low = unpacker.unpack_uint()
            high = unpacker.unpack_uint()
            raise RpcError(f"RPC version mismatch: server supports {low}..{high}")
        if reason == AUTH_ERROR:
            auth_status = unpacker.unpack_uint()
            raise RpcError(f"authentication error: status {auth_status}")
        raise RpcError(f"call denied: reason {reason}")
