"""Scietex VXI-11 client package.

A hand-rolled, zero-dependency VXI-11 client: an XDR codec, ONC RPC v2 over
TCP with RFC 5531 record marking, a portmapper lookup and the VXI-11 core
channel. The package works on Python 3.10 and later, including 3.13 and 3.14
where the standard library ``xdrlib`` module no longer exists.

Modules:
    core: The VXI-11 core channel client.
    device: The high-level VXI-11 device client.
    errors: The package error hierarchy.
    portmapper: The portmapper lookup for the core channel port.
    record: RFC 5531 record marking.
    rpc: The ONC RPC v2 client.
    xdr: The XDR codec.

Exports:
    CoreClient: The VXI-11 core channel client.
    RpcClient: The ONC RPC client.
    RpcError: The ONC RPC layer rejected the call.
    Vxi11Device: The high-level VXI-11 device client.
    Vxi11DeviceError: The VXI-11 device returned an error code.
    Vxi11Error: Base class for every error raised by this package.
    get_port: Resolve an RPC program to its TCP port.
"""

from __future__ import annotations

from .core import CoreClient
from .device import Vxi11Device
from .errors import RpcError, Vxi11DeviceError, Vxi11Error
from .portmapper import get_port
from .rpc import RpcClient
from .version import __version__

__all__ = [
    "CoreClient",
    "RpcClient",
    "RpcError",
    "Vxi11Device",
    "Vxi11DeviceError",
    "Vxi11Error",
    "__version__",
    "get_port",
]
