#!/usr/bin/env python3
"""Small subcommand CLI over ``Vxi11Device``.

Subcommands:
    query COMMAND   Write COMMAND and print the response.
    write DATA      Write DATA, print the byte count.
    read            Read and print one response. May block when no data is
                    available until the device timeout elapses.
    clear           Send a device clear.
    trigger         Send a device trigger.
    remote          Enter remote control mode.
    local           Return to local control.

Usage:
    python examples/06_cli.py 192.168.10.5 query "*IDN?"
    python examples/06_cli.py 192.168.10.5 read --max-bytes 256
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from scietex.vxi11 import Vxi11Device, Vxi11Error


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("host", help="instrument host name or IP address")
    parser.add_argument("--device", default="inst0", help="VXI-11 device name")
    parser.add_argument(
        "--timeout", type=float, default=10.0, help="I/O timeout in seconds"
    )
    subparsers = parser.add_subparsers(dest="action", required=True)

    query = subparsers.add_parser("query", help="write a command and read a reply")
    query.add_argument("command", nargs="?", default="*IDN?", help="command text")
    query.add_argument("--max-bytes", type=int, default=None, help="read budget")

    write = subparsers.add_parser("write", help="write data to the device")
    write.add_argument("data", help="data text to write")

    read = subparsers.add_parser("read", help="read one response")
    read.add_argument("--max-bytes", type=int, default=None, help="read budget")

    for name in ("clear", "trigger", "remote", "local"):
        subparsers.add_parser(name, help=f"send {name} to the device")

    return parser


def main() -> int:
    args = build_parser().parse_args()

    async def run() -> int:
        device = Vxi11Device(args.host, args.device, timeout=args.timeout)
        try:
            await device.open()
            if args.action == "query":
                response = await device.query(
                    args.command.encode(), max_bytes=args.max_bytes
                )
                print(response.decode(errors="replace").strip())
            elif args.action == "write":
                await device.write(args.data.encode())
                print(f"wrote {len(args.data.encode())} bytes")
            elif args.action == "read":
                response = await device.read(max_bytes=args.max_bytes)
                print(response.decode(errors="replace").strip())
            else:
                await getattr(device, args.action)()
                print(f"{args.action}: done")
        except Vxi11Error as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        finally:
            await device.close()
        return 0

    return asyncio.run(run())


if __name__ == "__main__":
    raise SystemExit(main())
