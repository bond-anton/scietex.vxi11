"""High-level VXI-11 device client.

:class:`Vxi11Device` owns one TCP connection to a VXI-11 instrument. It resolves
the core channel port through the portmapper, creates a link to the device name
and then moves bytes over that link. The connection is opened once and kept for
the life of the device; :meth:`Vxi11Device.close` destroys the link and closes
the socket.

The client is synchronous in its API but runs on asyncio: every method is a
coroutine, so a caller can await it from an asyncio application without a
thread.

Classes:
    Vxi11Device: One VXI-11 instrument connection.

Exports:
    Vxi11Device: The VXI-11 device client.
"""

from __future__ import annotations

import asyncio
import contextlib
import random
from typing import Final

from .core import (
    DEVICE_CORE_PROGRAM,
    DEVICE_CORE_VERSION,
    OP_FLAG_END,
    RX_CHR,
    RX_END,
    CoreClient,
)
from .errors import Vxi11Error
from .portmapper import PMAP_PORT, get_port

DEFAULT_DEVICE_NAME: Final = "inst0"
"""The VXI-11 device name of the default instrument."""

DEFAULT_TIMEOUT: Final = 10.0
"""Default I/O timeout in seconds."""

DEFAULT_LOCK_TIMEOUT: Final = 10.0
"""Default lock timeout in seconds."""

DEFAULT_MAX_RECV_SIZE: Final = 1024 * 1024
"""Largest receive size accepted from the device, in bytes."""


class Vxi11Device:
    """
    One VXI-11 instrument connection.

    Args:
        host: The instrument's host name or IP address.
        device: The VXI-11 device name, ``inst0`` for the default instrument.
        timeout: I/O timeout in seconds.
        lock_timeout: Lock timeout in seconds.
        client_id: The client identifier sent to the device; a random value
            when omitted.

    Attributes:
        is_open (bool): Whether the device holds an open link.
        host (str): The host the device connects to.
        device (str): The VXI-11 device name.
    """

    def __init__(  # noqa: PLR0913 - one keyword per connection setting
        self,
        host: str,
        device: str = DEFAULT_DEVICE_NAME,
        *,
        timeout: float = DEFAULT_TIMEOUT,
        lock_timeout: float = DEFAULT_LOCK_TIMEOUT,
        client_id: int | None = None,
        portmapper_port: int = PMAP_PORT,
    ) -> None:
        self._host = str(host)
        self._device = str(device)
        self._timeout = float(timeout)
        self._lock_timeout = float(lock_timeout)
        self._portmapper_port = int(portmapper_port)
        self._client_id = (
            random.getrandbits(31) if client_id is None else int(client_id)
        )
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._core: CoreClient | None = None
        self._link: int | None = None
        self._max_recv_size = DEFAULT_MAX_RECV_SIZE
        self._lock = asyncio.Lock()

    @property
    def is_open(self) -> bool:
        """Whether the device holds an open link."""
        return self._link is not None

    @property
    def host(self) -> str:
        """The host the device connects to."""
        return self._host

    @property
    def device(self) -> str:
        """The VXI-11 device name."""
        return self._device

    @property
    def max_recv_size(self) -> int:
        """The largest block the device accepts in one read or write."""
        return self._max_recv_size

    async def open(self) -> None:
        """
        Connect to the instrument and create a link.

        Opening an already-open device is a no-op.

        Raises:
            Vxi11Error: The portmapper or the device refused the connection.
            OSError: The host could not be reached.
        """
        async with self._lock:
            if self._link is not None:
                return
            port = await get_port(
                self._host,
                DEVICE_CORE_PROGRAM,
                DEVICE_CORE_VERSION,
                port=self._portmapper_port,
                timeout=self._timeout,
            )
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(self._host, port), timeout=self._timeout
            )
            core = CoreClient(reader, writer)
            try:
                link, _abort_port, max_recv_size = await asyncio.wait_for(
                    core.create_link(
                        self._client_id,
                        lock_timeout=self._lock_timeout_ms,
                        device=self._device,
                    ),
                    timeout=self._timeout,
                )
            except BaseException:
                writer.close()
                raise
            self._reader = reader
            self._writer = writer
            self._core = core
            self._link = link
            self._max_recv_size = min(max_recv_size, DEFAULT_MAX_RECV_SIZE)

    async def close(self) -> None:
        """Destroy the link and close the connection. Safe to repeat."""
        async with self._lock:
            core, link = self._core, self._link
            self._core = None
            self._link = None
            if core is not None and link is not None:
                # The link is being discarded either way; a failed destroy
                # means the device already dropped it.
                with contextlib.suppress(Vxi11Error, OSError, EOFError):
                    await core.destroy_link(link)
            writer, self._writer = self._writer, None
            self._reader = None
            if writer is not None:
                writer.close()
                # The connection is being discarded either way.
                with contextlib.suppress(OSError):
                    await writer.wait_closed()

    async def write(self, data: bytes) -> None:
        """
        Write bytes to the instrument.

        The data is split into blocks no larger than the device's maximum
        receive size; only the last block carries ``OP_FLAG_END``.

        Args:
            data: The bytes to write.

        Raises:
            Vxi11Error: The device reported an error.
            OSError: The connection failed.
        """
        core, link = self._require_open()
        offset = 0
        total = len(data)
        while offset < total:
            block = data[offset : offset + self._max_recv_size]
            offset += len(block)
            flags = OP_FLAG_END if offset >= total else 0
            written = await core.device_write(
                link,
                block,
                timeout=self._timeout_ms,
                lock_timeout=self._lock_timeout_ms,
                flags=flags,
            )
            if written != len(block):
                raise Vxi11Error(f"device_write wrote {written} of {len(block)} bytes")

    async def read(self, *, max_bytes: int | None = None) -> bytes:
        """
        Read one response from the instrument.

        Reads continue until the device signals the end of the message or the
        byte budget is spent.

        Args:
            max_bytes: Largest number of bytes to read, or ``None`` for the
                device's maximum receive size.

        Returns:
            bytes: The bytes read.

        Raises:
            Vxi11Error: The device reported an error.
            OSError: The connection failed.
        """
        core, link = self._require_open()
        budget = self._max_recv_size if max_bytes is None else int(max_bytes)
        chunks: list[bytes] = []
        total = 0
        while total < budget:
            request = min(self._max_recv_size, budget - total)
            reason, data = await core.device_read(
                link,
                request,
                timeout=self._timeout_ms,
                lock_timeout=self._lock_timeout_ms,
            )
            chunks.append(data)
            total += len(data)
            if reason & (RX_END | RX_CHR):
                break
        return b"".join(chunks)

    async def query(self, data: bytes, *, max_bytes: int | None = None) -> bytes:
        """Write ``data`` and read one response."""
        await self.write(data)
        return await self.read(max_bytes=max_bytes)

    async def clear(self) -> None:
        """Send a device clear."""
        core, link = self._require_open()
        await core.device_clear(
            link, timeout=self._timeout_ms, lock_timeout=self._lock_timeout_ms
        )

    async def trigger(self) -> None:
        """Send a device trigger."""
        core, link = self._require_open()
        await core.device_trigger(
            link, timeout=self._timeout_ms, lock_timeout=self._lock_timeout_ms
        )

    async def remote(self) -> None:
        """Put the instrument in remote mode."""
        core, link = self._require_open()
        await core.device_remote(
            link, timeout=self._timeout_ms, lock_timeout=self._lock_timeout_ms
        )

    async def local(self) -> None:
        """Return the instrument to local mode."""
        core, link = self._require_open()
        await core.device_local(
            link, timeout=self._timeout_ms, lock_timeout=self._lock_timeout_ms
        )

    @property
    def _timeout_ms(self) -> int:
        """The I/O timeout in milliseconds."""
        return int(self._timeout * 1000)

    @property
    def _lock_timeout_ms(self) -> int:
        """The lock timeout in milliseconds."""
        return int(self._lock_timeout * 1000)

    def _require_open(self) -> tuple[CoreClient, int]:
        """Return the core client and link, or raise when not open."""
        if self._core is None or self._link is None:
            raise Vxi11Error(f"{self._host} is not open")
        return self._core, self._link
