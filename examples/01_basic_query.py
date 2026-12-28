#!/usr/bin/env python3
"""Send ``*IDN?`` to a VXI-11 instrument and print the response.

Usage:
    python examples/01_basic_query.py 192.168.10.5
    python examples/01_basic_query.py 192.168.10.5 --device inst0 --timeout 5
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
        "--timeout", type=float, default=10.0, help="I/O timeout in seconds"
    )
    args = parser.parse_args()

    device = Vxi11Device(args.host, args.device, timeout=args.timeout)
    try:
        await device.open()
        response = await device.query(b"*IDN?")
    except Vxi11Error as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    finally:
        await device.close()

    print(response.decode(errors="replace").strip())
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
