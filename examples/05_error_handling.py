#!/usr/bin/env python3
"""Show how the package error hierarchy surfaces failures.

Use an unreachable host to observe a connection failure, or an invalid device
name such as ``inst99`` to observe ``Vxi11DeviceError`` with its code and
operation.

Exit codes:
    0: success
    1: unexpected error
    2: Vxi11DeviceError
    3: RpcError
    4: other Vxi11Error
    5: connection failure (OSError)

Usage:
    python examples/05_error_handling.py 192.168.10.5 --device inst99
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from scietex.vxi11 import RpcError, Vxi11Device, Vxi11DeviceError, Vxi11Error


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
    except Vxi11DeviceError as exc:
        print(
            f"device error: code={exc.code} operation={exc.operation}: {exc}",
            file=sys.stderr,
        )
        return 2
    except RpcError as exc:
        print(f"rpc error: {exc}", file=sys.stderr)
        return 3
    except Vxi11Error as exc:
        print(f"vxi11 error: {exc}", file=sys.stderr)
        return 4
    except OSError as exc:
        print(f"connection error: {exc}", file=sys.stderr)
        return 5
    except Exception as exc:  # noqa: BLE001 - report unexpected failures too
        print(f"unexpected error: {exc}", file=sys.stderr)
        return 1
    finally:
        await device.close()

    print(response.decode(errors="replace").strip())
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
