"""Portmapper client for resolving a VXI-11 program to its TCP port.

The portmapper (program 100000, version 2) listens on TCP port 111 and maps an
RPC program number to the port it is served on. VXI-11 core is program
``0x0607AF`` version 1; a client asks the portmapper for its port instead of
assuming the conventional 49152.

Functions:
    get_port: Resolve one RPC program to its TCP port.
"""

from __future__ import annotations

import asyncio
import contextlib
from typing import Final

from .errors import RpcError
from .rpc import RpcClient
from .xdr import Packer, Unpacker

PMAP_PROGRAM: Final = 100000
PMAP_VERSION: Final = 2
PMAP_PORT: Final = 111
PMAPPROC_GETPORT: Final = 3

IPPROTO_TCP: Final = 6


async def get_port(
    host: str,
    program: int,
    version: int,
    *,
    port: int = PMAP_PORT,
    timeout: float = 5.0,
) -> int:
    """
    Resolve an RPC program to its TCP port through the portmapper.

    Args:
        host: The instrument's host name or IP address.
        program: The RPC program number to resolve.
        version: The RPC program version to resolve.
        port: The portmapper's TCP port.
        timeout: Connection and call deadline in seconds.

    Returns:
        int: The TCP port the program is served on, or ``0`` when the program
        is not registered.

    Raises:
        RpcError: The portmapper rejected the call or the reply was malformed.
        OSError: The portmapper could not be reached.
    """
    reader, writer = await asyncio.wait_for(
        asyncio.open_connection(host, port), timeout=timeout
    )
    try:
        client = RpcClient(reader, writer, PMAP_PROGRAM, PMAP_VERSION)
        packer = Packer()
        packer.pack_uint(program)
        packer.pack_uint(version)
        packer.pack_uint(IPPROTO_TCP)
        packer.pack_uint(0)
        reply = await asyncio.wait_for(
            client.call(PMAPPROC_GETPORT, packer.get_buf()), timeout=timeout
        )
    finally:
        writer.close()
        # The connection is being discarded either way.
        with contextlib.suppress(OSError):
            await writer.wait_closed()
    unpacker = Unpacker(reply)
    resolved = unpacker.unpack_uint()
    unpacker.done()
    if resolved == 0:
        raise RpcError(
            f"program {program:#x} version {version} is not registered with "
            f"the portmapper on {host}"
        )
    return resolved
