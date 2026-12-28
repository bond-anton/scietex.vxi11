#!/usr/bin/env python3
"""Send a device-control operation to a VXI-11 instrument.

Warning: these operations change instrument state. ``clear`` aborts pending
operations and discards buffered output, ``trigger`` starts a device-specific
triggered action, ``remote`` enters remote control mode and ``local`` returns
to front-panel control. Run only against a device you intend to control.

Usage:
    python examples/03_device_control.py 192.168.10.5 --action clear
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
        "--action",
        required=True,
        choices=["clear", "trigger", "remote", "local"],
        help="device-control operation to send",
    )
    args = parser.parse_args()

    device = Vxi11Device(args.host, args.device)
    try:
        await device.open()
        await getattr(device, args.action)()
    except Vxi11Error as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    finally:
        await device.close()

    print(f"{args.action}: done")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
