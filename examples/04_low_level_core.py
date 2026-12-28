#!/usr/bin/env python3
"""Drive the VXI-11 core channel directly with ``CoreClient``.

Resolves the core-channel TCP port through the portmapper, opens a connection,
creates a link, sends ``*IDN?``, reads the reply and destroys the link.

The abort port returned by ``create_link`` is discarded by the high-level
client and the abort channel is unsupported, so this example ignores it too.

Usage:
    python examples/04_low_level_core.py 192.168.10.5
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import random
import sys

from scietex.vxi11 import CoreClient, Vxi11Error, get_port

CORE_PROGRAM = 0x0607AF
CORE_VERSION = 1


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", help="instrument host name or IP address")
    parser.add_argument("--device", default="inst0", help="VXI-11 device name")
    args = parser.parse_args()

    try:
        port = await get_port(args.host, CORE_PROGRAM, CORE_VERSION)
        reader, writer = await asyncio.open_connection(args.host, port)
    except (Vxi11Error, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    try:
        core = CoreClient(reader, writer)
        client_id = random.getrandbits(31)
        link, abort_port, max_recv_size = await core.create_link(
            client_id, device=args.device
        )
        print(f"link={link} abort_port={abort_port} max_recv_size={max_recv_size}")
        try:
            await core.device_write(link, b"*IDN?")
            _reason, response = await core.device_read(link, max_recv_size)
        finally:
            with contextlib.suppress(Vxi11Error):
                await core.destroy_link(link)
        print(response.decode(errors="replace").strip())
    except (Vxi11Error, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    finally:
        writer.close()
        with contextlib.suppress(OSError):
            await writer.wait_closed()

    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
