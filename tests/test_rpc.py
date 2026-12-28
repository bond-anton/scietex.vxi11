"""Tests for the ONC RPC client, driven through an asyncio TCP server."""

import asyncio
import contextlib
from collections.abc import Callable
from contextlib import asynccontextmanager

import pytest

try:
    from src.scietex.vxi11.errors import RpcError
    from src.scietex.vxi11.record import encode_record, read_record
    from src.scietex.vxi11.rpc import (
        AUTH_ERROR,
        CALL,
        MSG_ACCEPTED,
        MSG_DENIED,
        PROG_UNAVAIL,
        REPLY,
        RPC_MISMATCH,
        RPC_VERSION,
        SUCCESS,
        RpcClient,
    )
    from src.scietex.vxi11.xdr import Packer, Unpacker
except ImportError:
    from scietex.vxi11.errors import RpcError
    from scietex.vxi11.record import encode_record, read_record
    from scietex.vxi11.rpc import (
        AUTH_ERROR,
        CALL,
        MSG_ACCEPTED,
        MSG_DENIED,
        PROG_UNAVAIL,
        REPLY,
        RPC_MISMATCH,
        RPC_VERSION,
        SUCCESS,
        RpcClient,
    )
    from scietex.vxi11.xdr import Packer, Unpacker


def _accepted_reply(xid: int, body: bytes = b"") -> bytes:
    """Build an accepted reply with an AUTH_NULL verifier."""
    packer = Packer()
    packer.pack_uint(xid)
    packer.pack_uint(REPLY)
    packer.pack_uint(MSG_ACCEPTED)
    packer.pack_uint(0)
    packer.pack_opaque(b"")
    packer.pack_uint(SUCCESS)
    return packer.get_buf() + body


def _denied_reply(xid: int, reason: int, detail: bytes = b"") -> bytes:
    """Build a denied reply with the given denial reason."""
    packer = Packer()
    packer.pack_uint(xid)
    packer.pack_uint(REPLY)
    packer.pack_uint(MSG_DENIED)
    packer.pack_uint(reason)
    return packer.get_buf() + detail


class RpcServer:
    """A TCP server that answers ONC RPC calls with a canned reply."""

    def __init__(self, reply_for: Callable[[bytes], bytes] | None = None) -> None:
        self.calls: list[bytes] = []
        self._reply_for = reply_for or (lambda call: _accepted_reply(1))
        self._server: asyncio.AbstractServer | None = None
        self._writers: list[asyncio.StreamWriter] = []
        self._tasks: list[asyncio.Task[None]] = []
        self.port: int = 0

    async def __aenter__(self) -> "RpcServer":
        await self.start()
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.close()

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        sockets = self._server.sockets
        if not sockets:
            raise RuntimeError("RpcServer has no listening socket")
        self.port = sockets[0].getsockname()[1]

    async def _handle(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        self._writers.append(writer)
        self._tasks.append(asyncio.current_task())
        try:
            while True:
                call = await read_record(reader)
                self.calls.append(call)
                writer.write(encode_record(self._reply_for(call)))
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


@asynccontextmanager
async def connected_client(
    reply_for: Callable[[bytes], bytes] | None = None,
    *,
    program: int = 0x0607AF,
    version: int = 1,
):
    """Yield a server and an RPC client connected to it."""
    async with RpcServer(reply_for) as server:
        reader, writer = await asyncio.open_connection("127.0.0.1", server.port)
        try:
            yield server, RpcClient(reader, writer, program, version)
        finally:
            writer.close()
            with contextlib.suppress(OSError):
                await writer.wait_closed()


def _call_header(call: bytes) -> tuple[int, int, int, int, int]:
    """Decode the call header fields the tests assert on."""
    unpacker = Unpacker(call)
    xid = unpacker.unpack_uint()
    message_type = unpacker.unpack_uint()
    rpc_version = unpacker.unpack_uint()
    program = unpacker.unpack_uint()
    version = unpacker.unpack_uint()
    procedure = unpacker.unpack_uint()
    return xid, message_type, rpc_version, program, version, procedure


@pytest.mark.asyncio
async def test_call_sends_a_well_formed_call_header() -> None:
    async with connected_client() as (server, client):
        await client.call(10, b"\x00\x00\x00\x01")

    xid, message_type, rpc_version, program, version, procedure = _call_header(
        server.calls[0]
    )
    assert xid == 1
    assert message_type == CALL
    assert rpc_version == RPC_VERSION
    assert program == 0x0607AF
    assert version == 1
    assert procedure == 10


@pytest.mark.asyncio
async def test_call_appends_the_arguments_verbatim() -> None:
    async with connected_client() as (server, client):
        await client.call(10, b"\x00\x00\x00\x07")

    assert server.calls[0].endswith(b"\x00\x00\x00\x07")


@pytest.mark.asyncio
async def test_call_returns_the_reply_body() -> None:
    body = b"\x00\x00\x00\x2a"

    async with connected_client(lambda call: _accepted_reply(1, body)) as (
        _server,
        client,
    ):
        assert await client.call(10) == body


@pytest.mark.asyncio
async def test_call_increments_the_xid() -> None:
    def echo_xid(call: bytes) -> bytes:
        return _accepted_reply(Unpacker(call).unpack_uint())

    async with connected_client(echo_xid) as (server, client):
        await client.call(10)
        await client.call(11)

    assert _call_header(server.calls[0])[0] == 1
    assert _call_header(server.calls[1])[0] == 2


@pytest.mark.asyncio
async def test_call_rejects_a_mismatched_xid() -> None:
    async with connected_client(lambda call: _accepted_reply(99)) as (
        _server,
        client,
    ):
        with pytest.raises(RpcError, match="xid"):
            await client.call(10)


@pytest.mark.asyncio
async def test_call_rejects_a_non_reply_message() -> None:
    packer = Packer()
    packer.pack_uint(1)
    packer.pack_uint(CALL)

    async with connected_client(lambda call: packer.get_buf()) as (_server, client):
        with pytest.raises(RpcError, match="REPLY"):
            await client.call(10)


@pytest.mark.asyncio
async def test_call_reports_a_denied_rpc_mismatch() -> None:
    detail = Packer()
    detail.pack_uint(2)
    detail.pack_uint(2)

    async with connected_client(
        lambda call: _denied_reply(1, RPC_MISMATCH, detail.get_buf())
    ) as (_server, client):
        with pytest.raises(RpcError, match="version mismatch"):
            await client.call(10)


@pytest.mark.asyncio
async def test_call_reports_a_denied_auth_error() -> None:
    detail = Packer()
    detail.pack_uint(5)

    async with connected_client(
        lambda call: _denied_reply(1, AUTH_ERROR, detail.get_buf())
    ) as (_server, client):
        with pytest.raises(RpcError, match="authentication"):
            await client.call(10)


@pytest.mark.asyncio
async def test_call_reports_an_unavailable_program() -> None:
    packer = Packer()
    packer.pack_uint(1)
    packer.pack_uint(REPLY)
    packer.pack_uint(MSG_ACCEPTED)
    packer.pack_uint(0)
    packer.pack_opaque(b"")
    packer.pack_uint(PROG_UNAVAIL)

    async with connected_client(lambda call: packer.get_buf()) as (_server, client):
        with pytest.raises(RpcError, match="program unavailable"):
            await client.call(10)
