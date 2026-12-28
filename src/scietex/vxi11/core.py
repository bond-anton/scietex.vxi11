"""VXI-11 core channel client.

The core channel is RPC program ``0x0607AF`` version 1. A client creates a link
to one device name (``inst0`` for the default instrument), then writes and reads
bytes over that link. The link is destroyed when the client is done.

The channel is a thin RPC wrapper: every method encodes its arguments, calls
one procedure and decodes the reply body. A non-zero VXI-11 error code in the
reply raises :class:`~scietex.vxi11.errors.Vxi11DeviceError`.

Classes:
    CoreClient: One VXI-11 core channel connection.

Exports:
    CoreClient: The VXI-11 core channel client.
"""

from __future__ import annotations

import asyncio
from typing import Final

from .errors import Vxi11DeviceError
from .rpc import RpcClient
from .xdr import Packer, Unpacker

DEVICE_CORE_PROGRAM: Final = 0x0607AF
DEVICE_CORE_VERSION: Final = 1

CREATE_LINK: Final = 10
DEVICE_WRITE: Final = 11
DEVICE_READ: Final = 12
DEVICE_READSTB: Final = 13
DEVICE_TRIGGER: Final = 14
DEVICE_CLEAR: Final = 15
DEVICE_REMOTE: Final = 16
DEVICE_LOCAL: Final = 17
DEVICE_LOCK: Final = 18
DEVICE_UNLOCK: Final = 19
DEVICE_ENABLE_SRQ: Final = 20
DEVICE_DOCMD: Final = 22
DESTROY_LINK: Final = 23

OP_FLAG_WAIT_BLOCK: Final = 1
OP_FLAG_END: Final = 8
OP_FLAG_TERMCHAR_SET: Final = 128

RX_REQCNT: Final = 1
RX_CHR: Final = 2
RX_END: Final = 4


class CoreClient:
    """
    One VXI-11 core channel connection.

    Args:
        reader: The stream to read replies from.
        writer: The stream to write calls to.
    """

    def __init__(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        self._rpc = RpcClient(reader, writer, DEVICE_CORE_PROGRAM, DEVICE_CORE_VERSION)

    async def create_link(
        self,
        client_id: int,
        *,
        lock_device: bool = False,
        lock_timeout: int = 0,
        device: str = "inst0",
    ) -> tuple[int, int, int]:
        """
        Create a link to one device.

        Args:
            client_id: The client identifier sent to the device.
            lock_device: Whether to lock the device for this link.
            lock_timeout: Lock timeout in milliseconds.
            device: The device name, ``inst0`` for the default instrument.

        Returns:
            tuple[int, int, int]: The link identifier, the abort port and the
            maximum receive size.

        Raises:
            Vxi11DeviceError: The device refused the link.
        """
        packer = Packer()
        packer.pack_int(client_id)
        packer.pack_bool(lock_device)
        packer.pack_uint(lock_timeout)
        packer.pack_string(device)
        reply = await self._rpc.call(CREATE_LINK, packer.get_buf())
        unpacker = Unpacker(reply)
        error = unpacker.unpack_int()
        link = unpacker.unpack_int()
        abort_port = unpacker.unpack_uint()
        max_recv_size = unpacker.unpack_uint()
        unpacker.done()
        if error:
            raise Vxi11DeviceError(error, "create_link")
        return link, abort_port, max_recv_size

    async def device_write(
        self,
        link: int,
        data: bytes,
        *,
        timeout: int = 0,
        lock_timeout: int = 0,
        flags: int = OP_FLAG_END,
    ) -> int:
        """
        Write bytes to the device.

        Args:
            link: The link identifier from :meth:`create_link`.
            data: The bytes to write.
            timeout: I/O timeout in milliseconds.
            lock_timeout: Lock timeout in milliseconds.
            flags: VXI-11 write flags; ``OP_FLAG_END`` marks the last block.

        Returns:
            int: The number of bytes written.

        Raises:
            Vxi11DeviceError: The device reported an error.
        """
        packer = Packer()
        packer.pack_int(link)
        packer.pack_uint(timeout)
        packer.pack_uint(lock_timeout)
        packer.pack_int(flags)
        packer.pack_opaque(data)
        reply = await self._rpc.call(DEVICE_WRITE, packer.get_buf())
        unpacker = Unpacker(reply)
        error = unpacker.unpack_int()
        size = unpacker.unpack_uint()
        unpacker.done()
        if error:
            raise Vxi11DeviceError(error, "device_write")
        return size

    async def device_read(  # noqa: PLR0913 - mirrors the VXI-11 procedure
        self,
        link: int,
        request_size: int,
        *,
        timeout: int = 0,
        lock_timeout: int = 0,
        flags: int = 0,
        term_char: int = 0,
    ) -> tuple[int, bytes]:
        """
        Read bytes from the device.

        Args:
            link: The link identifier from :meth:`create_link`.
            request_size: The largest number of bytes to return.
            timeout: I/O timeout in milliseconds.
            lock_timeout: Lock timeout in milliseconds.
            flags: VXI-11 read flags.
            term_char: The termination character when ``OP_FLAG_TERMCHAR_SET``
                is set, otherwise ignored.

        Returns:
            tuple[int, bytes]: The read reason flags and the bytes read.

        Raises:
            Vxi11DeviceError: The device reported an error.
        """
        packer = Packer()
        packer.pack_int(link)
        packer.pack_uint(request_size)
        packer.pack_uint(timeout)
        packer.pack_uint(lock_timeout)
        packer.pack_int(flags)
        packer.pack_int(term_char)
        reply = await self._rpc.call(DEVICE_READ, packer.get_buf())
        unpacker = Unpacker(reply)
        error = unpacker.unpack_int()
        reason = unpacker.unpack_int()
        data = unpacker.unpack_opaque()
        unpacker.done()
        if error:
            raise Vxi11DeviceError(error, "device_read")
        return reason, data

    async def device_clear(
        self, link: int, *, timeout: int = 0, lock_timeout: int = 0
    ) -> None:
        """Send a device clear to the device."""
        await self._generic(DEVICE_CLEAR, link, timeout, lock_timeout, "device_clear")

    async def device_trigger(
        self, link: int, *, timeout: int = 0, lock_timeout: int = 0
    ) -> None:
        """Send a device trigger to the device."""
        await self._generic(
            DEVICE_TRIGGER, link, timeout, lock_timeout, "device_trigger"
        )

    async def device_remote(
        self, link: int, *, timeout: int = 0, lock_timeout: int = 0
    ) -> None:
        """Put the device in remote mode."""
        await self._generic(DEVICE_REMOTE, link, timeout, lock_timeout, "device_remote")

    async def device_local(
        self, link: int, *, timeout: int = 0, lock_timeout: int = 0
    ) -> None:
        """Return the device to local mode."""
        await self._generic(DEVICE_LOCAL, link, timeout, lock_timeout, "device_local")

    async def destroy_link(self, link: int) -> None:
        """Destroy a link created by :meth:`create_link`."""
        packer = Packer()
        packer.pack_int(link)
        reply = await self._rpc.call(DESTROY_LINK, packer.get_buf())
        unpacker = Unpacker(reply)
        error = unpacker.unpack_int()
        unpacker.done()
        if error:
            raise Vxi11DeviceError(error, "destroy_link")

    async def _generic(
        self,
        procedure: int,
        link: int,
        timeout: int,
        lock_timeout: int,
        operation: str,
    ) -> None:
        """Call a procedure that takes the generic link parameters."""
        packer = Packer()
        packer.pack_int(link)
        packer.pack_int(0)
        packer.pack_uint(lock_timeout)
        packer.pack_uint(timeout)
        reply = await self._rpc.call(procedure, packer.get_buf())
        unpacker = Unpacker(reply)
        error = unpacker.unpack_int()
        unpacker.done()
        if error:
            raise Vxi11DeviceError(error, operation)
