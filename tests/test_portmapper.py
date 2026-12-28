"""Tests for the portmapper lookup."""

import asyncio
import contextlib

import pytest

try:
    from src.scietex.vxi11.errors import RpcError
    from src.scietex.vxi11.portmapper import (
        IPPROTO_TCP,
        PMAP_PORT,
        PMAP_PROGRAM,
        PMAP_VERSION,
        PMAPPROC_GETPORT,
        get_port,
    )
    from src.scietex.vxi11.record import encode_record, read_record
    from src.scietex.vxi11.rpc import MSG_ACCEPTED, REPLY, SUCCESS
    from src.scietex.vxi11.xdr import Packer, Unpacker
except ImportError:
    from scietex.vxi11.errors import RpcError
    from scietex.vxi11.portmapper import (
        IPPROTO_TCP,
        PMAP_PORT,
        PMAP_PROGRAM,
        PMAP_VERSION,
        PMAPPROC_GETPORT,
        get_port,
    )
    from scietex.vxi11.record import encode_record, read_record
    from scietex.vxi11.rpc import MSG_ACCEPTED, REPLY, SUCCESS
    from scietex.vxi11.xdr import Packer, Unpacker


def _reply(xid: int, port: int) -> bytes:
    packer = Packer()
    packer.pack_uint(xid)
    packer.pack_uint(REPLY)
    packer.pack_uint(MSG_ACCEPTED)
    packer.pack_uint(0)
    packer.pack_opaque(b"")
    packer.pack_uint(SUCCESS)
    packer.pack_uint(port)
    return packer.get_buf()


class PortmapperServer:
    """A TCP server that answers GETPORT with a fixed port."""

    def __init__(self, port: int) -> None:
        self.port = port
        self.calls: list[bytes] = []
        self._server: asyncio.AbstractServer | None = None
        self._writers: list[asyncio.StreamWriter] = []
        self._tasks: list[asyncio.Task[None]] = []
        self.listen_port: int = 0

    async def __aenter__(self) -> "PortmapperServer":
        await self.start()
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.close()

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        sockets = self._server.sockets
        if not sockets:
            raise RuntimeError("PortmapperServer has no listening socket")
        self.listen_port = sockets[0].getsockname()[1]

    async def _handle(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        self._writers.append(writer)
        self._tasks.append(asyncio.current_task())
        try:
            while True:
                call = await read_record(reader)
                self.calls.append(call)
                writer.write(encode_record(_reply(1, self.port)))
                await writer.drain()
        except (EOFError, ConnectionError, asyncio.CancelledError):
            return
        finally:
            with contextlib.suppress(OSError):
                writer.close()

    async def close(self) -> None:
        server, self._server = self._server, None
        if server is not None:
            server.close()
        for writer in self._writers:
            with contextlib.suppress(OSError):
                writer.close()
        self._writers.clear()
        tasks, self._tasks = self._tasks, []
        for task in tasks:
            if task is not None:
                task.cancel()
        for task in tasks:
            if task is not None:
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task
        if server is not None:
            with contextlib.suppress(Exception):
                await server.wait_closed()


@pytest.mark.asyncio
async def test_get_port_returns_the_resolved_port() -> None:
    async with PortmapperServer(49152) as server:
        port = await get_port("127.0.0.1", 0x0607AF, 1, port=server.listen_port)

    assert port == 49152


@pytest.mark.asyncio
async def test_get_port_sends_the_mapping_arguments() -> None:
    async with PortmapperServer(49152) as server:
        await get_port("127.0.0.1", 0x0607AF, 1, port=server.listen_port)

    unpacker = Unpacker(server.calls[0])
    unpacker.unpack_uint()  # xid
    unpacker.unpack_uint()  # message type
    unpacker.unpack_uint()  # rpc version
    program = unpacker.unpack_uint()
    version = unpacker.unpack_uint()
    procedure = unpacker.unpack_uint()
    unpacker.unpack_uint()  # cred flavor
    unpacker.unpack_opaque()  # cred body
    unpacker.unpack_uint()  # verf flavor
    unpacker.unpack_opaque()  # verf body
    assert program == PMAP_PROGRAM
    assert version == PMAP_VERSION
    assert procedure == PMAPPROC_GETPORT
    assert unpacker.unpack_uint() == 0x0607AF
    assert unpacker.unpack_uint() == 1
    assert unpacker.unpack_uint() == IPPROTO_TCP
    assert unpacker.unpack_uint() == 0


@pytest.mark.asyncio
async def test_get_port_rejects_an_unregistered_program() -> None:
    async with PortmapperServer(0) as server:
        with pytest.raises(RpcError, match="not registered"):
            await get_port("127.0.0.1", 0x0607AF, 1, port=server.listen_port)


def test_portmapper_constants() -> None:
    assert PMAP_PROGRAM == 100000
    assert PMAP_VERSION == 2
    assert PMAP_PORT == 111
    assert IPPROTO_TCP == 6
