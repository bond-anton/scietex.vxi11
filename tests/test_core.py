"""Tests for the VXI-11 core channel client."""

import asyncio
import contextlib
from collections.abc import Callable
from contextlib import asynccontextmanager

import pytest

try:
    from src.scietex.vxi11.core import (
        CREATE_LINK,
        DESTROY_LINK,
        DEVICE_CLEAR,
        DEVICE_LOCAL,
        DEVICE_READ,
        DEVICE_REMOTE,
        DEVICE_TRIGGER,
        DEVICE_WRITE,
        OP_FLAG_END,
        RX_END,
        CoreClient,
    )
    from src.scietex.vxi11.errors import Vxi11DeviceError
    from src.scietex.vxi11.record import encode_record, read_record
    from src.scietex.vxi11.rpc import MSG_ACCEPTED, REPLY, SUCCESS
    from src.scietex.vxi11.xdr import Packer, Unpacker
except ImportError:
    from scietex.vxi11.core import (
        CREATE_LINK,
        DESTROY_LINK,
        DEVICE_CLEAR,
        DEVICE_LOCAL,
        DEVICE_READ,
        DEVICE_REMOTE,
        DEVICE_TRIGGER,
        DEVICE_WRITE,
        OP_FLAG_END,
        RX_END,
        CoreClient,
    )
    from scietex.vxi11.errors import Vxi11DeviceError
    from scietex.vxi11.record import encode_record, read_record
    from scietex.vxi11.rpc import MSG_ACCEPTED, REPLY, SUCCESS
    from scietex.vxi11.xdr import Packer, Unpacker


def _reply(xid: int, body: bytes) -> bytes:
    packer = Packer()
    packer.pack_uint(xid)
    packer.pack_uint(REPLY)
    packer.pack_uint(MSG_ACCEPTED)
    packer.pack_uint(0)
    packer.pack_opaque(b"")
    packer.pack_uint(SUCCESS)
    return packer.get_buf() + body


def _create_link_body(error: int = 0, link: int = 3000) -> bytes:
    packer = Packer()
    packer.pack_int(error)
    packer.pack_int(link)
    packer.pack_uint(0)
    packer.pack_uint(1024)
    return packer.get_buf()


def _write_body(error: int = 0, size: int = 6) -> bytes:
    packer = Packer()
    packer.pack_int(error)
    packer.pack_uint(size)
    return packer.get_buf()


def _read_body(error: int = 0, reason: int = RX_END, data: bytes = b"") -> bytes:
    packer = Packer()
    packer.pack_int(error)
    packer.pack_int(reason)
    packer.pack_opaque(data)
    return packer.get_buf()


def _error_body(error: int) -> bytes:
    packer = Packer()
    packer.pack_int(error)
    return packer.get_buf()


class CoreServer:
    """A TCP server that answers VXI-11 core calls with canned bodies."""

    def __init__(self, body_for: Callable[[int], bytes] | None = None) -> None:
        self.calls: list[bytes] = []
        self._body_for = body_for or (lambda procedure: _error_body(0))
        self._server: asyncio.AbstractServer | None = None
        self._writers: list[asyncio.StreamWriter] = []
        self._tasks: list[asyncio.Task[None]] = []
        self.port: int = 0

    async def __aenter__(self) -> "CoreServer":
        await self.start()
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.close()

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        sockets = self._server.sockets
        if not sockets:
            raise RuntimeError("CoreServer has no listening socket")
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
                procedure = _procedure(call)
                writer.write(encode_record(_reply(1, self._body_for(procedure))))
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


def _procedure(call: bytes) -> int:
    """Return the procedure number of a call record."""
    unpacker = Unpacker(call)
    unpacker.unpack_uint()  # xid
    unpacker.unpack_uint()  # message type
    unpacker.unpack_uint()  # rpc version
    unpacker.unpack_uint()  # program
    unpacker.unpack_uint()  # version
    return unpacker.unpack_uint()


def _arguments(call: bytes) -> Unpacker:
    """Return an unpacker positioned at the procedure arguments."""
    unpacker = Unpacker(call)
    unpacker.unpack_uint()  # xid
    unpacker.unpack_uint()  # message type
    unpacker.unpack_uint()  # rpc version
    unpacker.unpack_uint()  # program
    unpacker.unpack_uint()  # version
    unpacker.unpack_uint()  # procedure
    unpacker.unpack_uint()  # cred flavor
    unpacker.unpack_opaque()  # cred body
    unpacker.unpack_uint()  # verf flavor
    unpacker.unpack_opaque()  # verf body
    return unpacker


@asynccontextmanager
async def connected_core(body_for: Callable[[int], bytes] | None = None):
    """Yield a server and a core client connected to it."""
    async with CoreServer(body_for) as server:
        reader, writer = await asyncio.open_connection("127.0.0.1", server.port)
        try:
            yield server, CoreClient(reader, writer)
        finally:
            writer.close()
            with contextlib.suppress(OSError):
                await writer.wait_closed()


@pytest.mark.asyncio
async def test_create_link_returns_the_link_details() -> None:
    async with connected_core(lambda procedure: _create_link_body()) as (
        _server,
        client,
    ):
        link, abort_port, max_recv_size = await client.create_link(12345)

    assert link == 3000
    assert abort_port == 0
    assert max_recv_size == 1024


@pytest.mark.asyncio
async def test_create_link_sends_the_device_name() -> None:
    async with connected_core(lambda procedure: _create_link_body()) as (
        server,
        client,
    ):
        await client.create_link(12345, device="inst0")

    assert _procedure(server.calls[0]) == CREATE_LINK
    args = _arguments(server.calls[0])
    assert args.unpack_int() == 12345
    assert args.unpack_bool() is False
    assert args.unpack_uint() == 0
    assert args.unpack_string() == "inst0"


@pytest.mark.asyncio
async def test_create_link_raises_on_a_device_error() -> None:
    async with connected_core(lambda procedure: _create_link_body(error=3)) as (
        _server,
        client,
    ):
        with pytest.raises(Vxi11DeviceError) as excinfo:
            await client.create_link(12345)

    assert excinfo.value.code == 3
    assert excinfo.value.operation == "create_link"


@pytest.mark.asyncio
async def test_device_write_returns_the_byte_count() -> None:
    async with connected_core(lambda procedure: _write_body(size=6)) as (
        _server,
        client,
    ):
        written = await client.device_write(3000, b"*IDN?\n")

    assert written == 6


@pytest.mark.asyncio
async def test_device_write_sends_the_data_and_flags() -> None:
    async with connected_core(lambda procedure: _write_body()) as (server, client):
        await client.device_write(3000, b"*IDN?\n", timeout=5000, lock_timeout=10000)

    assert _procedure(server.calls[0]) == DEVICE_WRITE
    args = _arguments(server.calls[0])
    assert args.unpack_int() == 3000
    assert args.unpack_uint() == 5000
    assert args.unpack_uint() == 10000
    assert args.unpack_int() == OP_FLAG_END
    assert args.unpack_opaque() == b"*IDN?\n"


@pytest.mark.asyncio
async def test_device_write_raises_on_a_device_error() -> None:
    async with connected_core(lambda procedure: _write_body(error=4)) as (
        _server,
        client,
    ):
        with pytest.raises(Vxi11DeviceError) as excinfo:
            await client.device_write(3000, b"*IDN?\n")

    assert excinfo.value.code == 4
    assert excinfo.value.operation == "device_write"


@pytest.mark.asyncio
async def test_device_read_returns_the_reason_and_data() -> None:
    async with connected_core(
        lambda procedure: _read_body(reason=RX_END, data=b"1.23\n")
    ) as (_server, client):
        reason, data = await client.device_read(3000, 1024)

    assert reason == RX_END
    assert data == b"1.23\n"


@pytest.mark.asyncio
async def test_device_read_sends_the_request_parameters() -> None:
    async with connected_core(lambda procedure: _read_body()) as (server, client):
        await client.device_read(
            3000, 1024, timeout=5000, lock_timeout=10000, flags=0, term_char=10
        )

    assert _procedure(server.calls[0]) == DEVICE_READ
    args = _arguments(server.calls[0])
    assert args.unpack_int() == 3000
    assert args.unpack_uint() == 1024
    assert args.unpack_uint() == 5000
    assert args.unpack_uint() == 10000
    assert args.unpack_int() == 0
    assert args.unpack_int() == 10


@pytest.mark.asyncio
async def test_device_read_raises_on_a_device_error() -> None:
    async with connected_core(lambda procedure: _read_body(error=15)) as (
        _server,
        client,
    ):
        with pytest.raises(Vxi11DeviceError) as excinfo:
            await client.device_read(3000, 1024)

    assert excinfo.value.code == 15
    assert excinfo.value.operation == "device_read"


@pytest.mark.asyncio
async def test_destroy_link_sends_the_link() -> None:
    async with connected_core(lambda procedure: _error_body(0)) as (server, client):
        await client.destroy_link(3000)

    assert _procedure(server.calls[0]) == DESTROY_LINK
    assert _arguments(server.calls[0]).unpack_int() == 3000


@pytest.mark.asyncio
async def test_destroy_link_raises_on_a_device_error() -> None:
    async with connected_core(lambda procedure: _error_body(4)) as (_server, client):
        with pytest.raises(Vxi11DeviceError) as excinfo:
            await client.destroy_link(3000)

    assert excinfo.value.code == 4
    assert excinfo.value.operation == "destroy_link"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "procedure"),
    [
        ("device_clear", DEVICE_CLEAR),
        ("device_trigger", DEVICE_TRIGGER),
        ("device_remote", DEVICE_REMOTE),
        ("device_local", DEVICE_LOCAL),
    ],
)
async def test_generic_operations_send_the_link(method: str, procedure: int) -> None:
    async with connected_core(lambda proc: _error_body(0)) as (server, client):
        await getattr(client, method)(3000)

    assert _procedure(server.calls[0]) == procedure
    args = _arguments(server.calls[0])
    assert args.unpack_int() == 3000
    assert args.unpack_int() == 0
    assert args.unpack_uint() == 0
    assert args.unpack_uint() == 0


@pytest.mark.asyncio
async def test_generic_operation_raises_on_a_device_error() -> None:
    async with connected_core(lambda procedure: _error_body(8)) as (_server, client):
        with pytest.raises(Vxi11DeviceError) as excinfo:
            await client.device_clear(3000)

    assert excinfo.value.code == 8
    assert excinfo.value.operation == "device_clear"
