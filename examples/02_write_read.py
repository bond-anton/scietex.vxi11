#!/usr/bin/env python3
"""Write a command and read one response as separate VXI-11 operations.

``query()`` combines ``write()`` and ``read()``. Neither method adds a
terminator: the command bytes are sent exactly as given and the device decides
when the response ends.

Usage:
    python examples/02_write_read.py 192.168.10.5 --command "*IDN?"
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from scietex.vxi11 import Vxi11Device, Vxi11Error


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", help="instrument host name or IP address")
    parser.add_argument("--device", default="inst0", help="VXI-11 device name")
    parser.add_argument(
        "--command", default="*IDN?", help="command text to send to the device"
    )
    parser.add_argument(
        "--max-bytes", type=int, default=None, help="maximum response bytes to read"
    )
    args = parser.parse_args()

    device = Vxi11Device(args.host, args.device)
    try:
        await device.open()
        await device.write(args.command.encode())
        response = await device.read(max_bytes=args.max_bytes)
    except Vxi11Error as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    finally:
        await device.close()

    print(response.decode(errors="replace"))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
