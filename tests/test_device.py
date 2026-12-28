"""Tests for the high-level VXI-11 device client.

The device resolves the core channel port through the portmapper, so the fake
server answers both the portmapper and the core channel on one listener: the
portmapper reply points at the listener's own port.
"""

import asyncio
import contextlib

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
    )
    from src.scietex.vxi11.device import Vxi11Device
    from src.scietex.vxi11.errors import Vxi11DeviceError, Vxi11Error
    from src.scietex.vxi11.portmapper import PMAPPROC_GETPORT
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
    )
    from scietex.vxi11.device import Vxi11Device
    from scietex.vxi11.errors import Vxi11DeviceError, Vxi11Error
    from scietex.vxi11.portmapper import PMAPPROC_GETPORT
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


def _call_header(call: bytes) -> tuple[int, int, int]:
    """Return the xid, program and procedure of a call record."""
    unpacker = Unpacker(call)
    xid = unpacker.unpack_uint()
    unpacker.unpack_uint()  # message type
    unpacker.unpack_uint()  # rpc version
    program = unpacker.unpack_uint()
    unpacker.unpack_uint()  # version
    procedure = unpacker.unpack_uint()
    return xid, program, procedure


def _arguments(call: bytes) -> Unpacker:
    """Return an unpacker positioned at the procedure arguments."""
    unpacker = Unpacker(call)
    for _ in range(6):
        unpacker.unpack_uint()
    unpacker.unpack_uint()  # cred flavor
    unpacker.unpack_opaque()  # cred body
    unpacker.unpack_uint()  # verf flavor
    unpacker.unpack_opaque()  # verf body
    return unpacker


class FakeInstrument:
    """A TCP server that answers the portmapper and the VXI-11 core channel."""

    def __init__(
        self,
        *,
        max_recv_size: int = 1024,
        response: bytes = b"1.23\n",
        create_link_error: int = 0,
        read_error: int = 0,
    ) -> None:
        self.max_recv_size = max_recv_size
        self.response = response
        self.create_link_error = create_link_error
        self.read_error = read_error
        self.calls: list[bytes] = []
        self.written: list[bytes] = []
        self._server: asyncio.AbstractServer | None = None
        self._writers: list[asyncio.StreamWriter] = []
        self._tasks: list[asyncio.Task[None]] = []
        self.port: int = 0

    async def __aenter__(self) -> "FakeInstrument":
        await self.start()
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.close()

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        sockets = self._server.sockets
        if not sockets:
            raise RuntimeError("FakeInstrument has no listening socket")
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
                writer.write(encode_record(self._answer(call)))
                await writer.drain()
        except (EOFError, ConnectionError, asyncio.CancelledError):
            return
        finally:
            with contextlib.suppress(OSError):
                writer.close()

    def _answer(self, call: bytes) -> bytes:
        xid, _program, procedure = _call_header(call)
        if procedure == PMAPPROC_GETPORT:
            packer = Packer()
            packer.pack_uint(self.port)
            return _reply(xid, packer.get_buf())
        if procedure == CREATE_LINK:
            packer = Packer()
            packer.pack_int(self.create_link_error)
            packer.pack_int(3000)
            packer.pack_uint(0)
            packer.pack_uint(self.max_recv_size)
            return _reply(xid, packer.get_buf())
        if procedure == DEVICE_WRITE:
            args = _arguments(call)
            args.unpack_int()  # link
            args.unpack_uint()  # timeout
            args.unpack_uint()  # lock timeout
            args.unpack_int()  # flags
            data = args.unpack_opaque()
            self.written.append(data)
            packer = Packer()
            packer.pack_int(0)
            packer.pack_uint(len(data))
            return _reply(xid, packer.get_buf())
        if procedure == DEVICE_READ:
            args = _arguments(call)
            args.unpack_int()  # link
            request_size = args.unpack_uint()
            packer = Packer()
            packer.pack_int(self.read_error)
            packer.pack_int(RX_END)
            packer.pack_opaque(self.response[:request_size])
            return _reply(xid, packer.get_buf())
        packer = Packer()
        packer.pack_int(0)
        return _reply(xid, packer.get_buf())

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


def _device(port: int, **kwargs: object) -> Vxi11Device:
    """Build a device pointed at the fake instrument's portmapper port."""
    return Vxi11Device("127.0.0.1", client_id=12345, portmapper_port=port, **kwargs)


@pytest.mark.asyncio
async def test_open_creates_a_link_and_reports_the_max_recv_size() -> None:
    async with FakeInstrument(max_recv_size=512) as instrument:
        device = _device(instrument.port)
        await device.open()
        try:
            assert device.is_open
            assert device.max_recv_size == 512
        finally:
            await device.close()


@pytest.mark.asyncio
async def test_open_is_idempotent() -> None:
    async with FakeInstrument() as instrument:
        device = _device(instrument.port)
        await device.open()
        await device.open()
        try:
            create_links = [
                call
                for call in instrument.calls
                if _call_header(call)[2] == CREATE_LINK
            ]
            assert len(create_links) == 1
        finally:
            await device.close()


@pytest.mark.asyncio
async def test_open_raises_on_a_device_error() -> None:
    async with FakeInstrument(create_link_error=3) as instrument:
        device = _device(instrument.port)
        with pytest.raises(Vxi11DeviceError) as excinfo:
            await device.open()

    assert excinfo.value.code == 3
    assert not device.is_open


@pytest.mark.asyncio
async def test_query_writes_and_reads() -> None:
    async with FakeInstrument(response=b"UNI-T,UT8806\n") as instrument:
        device = _device(instrument.port)
        await device.open()
        try:
            reply = await device.query(b"*IDN?\n")
        finally:
            await device.close()

    assert reply == b"UNI-T,UT8806\n"
    assert instrument.written == [b"*IDN?\n"]


@pytest.mark.asyncio
async def test_write_splits_blocks_at_the_max_recv_size() -> None:
    async with FakeInstrument(max_recv_size=4) as instrument:
        device = _device(instrument.port)
        await device.open()
        try:
            await device.write(b"abcdefghij")
        finally:
            await device.close()

    assert instrument.written == [b"abcd", b"efgh", b"ij"]


@pytest.mark.asyncio
async def test_write_sets_end_only_on_the_last_block() -> None:
    async with FakeInstrument(max_recv_size=4) as instrument:
        device = _device(instrument.port)
        await device.open()
        try:
            await device.write(b"abcdefghij")
        finally:
            await device.close()

    flags = []
    for call in instrument.calls:
        if _call_header(call)[2] != DEVICE_WRITE:
            continue
        args = _arguments(call)
        args.unpack_int()  # link
        args.unpack_uint()  # timeout
        args.unpack_uint()  # lock timeout
        flags.append(args.unpack_int())
    assert flags == [0, 0, OP_FLAG_END]


@pytest.mark.asyncio
async def test_read_continues_until_the_end_reason() -> None:
    async with FakeInstrument(response=b"abcdefgh") as instrument:
        device = _device(instrument.port)
        await device.open()
        try:
            reply = await device.read(max_bytes=8)
        finally:
            await device.close()

    assert reply == b"abcdefgh"


@pytest.mark.asyncio
async def test_read_raises_on_a_device_error() -> None:
    async with FakeInstrument(read_error=15) as instrument:
        device = _device(instrument.port)
        await device.open()
        try:
            with pytest.raises(Vxi11DeviceError) as excinfo:
                await device.read()
        finally:
            await device.close()

    assert excinfo.value.code == 15


@pytest.mark.asyncio
async def test_close_destroys_the_link() -> None:
    async with FakeInstrument() as instrument:
        device = _device(instrument.port)
        await device.open()
        await device.close()

    procedures = [_call_header(call)[2] for call in instrument.calls]
    assert DESTROY_LINK in procedures
    assert not device.is_open


@pytest.mark.asyncio
async def test_close_is_idempotent() -> None:
    async with FakeInstrument() as instrument:
        device = _device(instrument.port)
        await device.open()
        await device.close()
        await device.close()

    assert not device.is_open


@pytest.mark.asyncio
async def test_operations_require_an_open_device() -> None:
    device = Vxi11Device("127.0.0.1")
    with pytest.raises(Vxi11Error, match="not open"):
        await device.write(b"*IDN?\n")
    with pytest.raises(Vxi11Error, match="not open"):
        await device.read()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "procedure"),
    [
        ("clear", DEVICE_CLEAR),
        ("trigger", DEVICE_TRIGGER),
        ("remote", DEVICE_REMOTE),
        ("local", DEVICE_LOCAL),
    ],
)
async def test_generic_operations_reach_the_device(method: str, procedure: int) -> None:
    async with FakeInstrument() as instrument:
        device = _device(instrument.port)
        await device.open()
        try:
            await getattr(device, method)()
        finally:
            await device.close()

    procedures = [_call_header(call)[2] for call in instrument.calls]
    assert procedure in procedures


def test_device_properties() -> None:
    device = Vxi11Device("192.168.10.5", "inst0")
    assert device.host == "192.168.10.5"
    assert device.device == "inst0"
    assert not device.is_open
