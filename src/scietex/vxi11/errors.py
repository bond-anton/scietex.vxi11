"""Errors raised by the VXI-11 client.

The hierarchy separates three failure classes: a transport or framing failure
(:class:`Vxi11Error`), an RPC-level rejection (:class:`RpcError`), and a VXI-11
device error returned in the reply body (:class:`Vxi11DeviceError`).

Classes:
    Vxi11Error: Base class for every error raised by this package.
    RpcError: The ONC RPC layer rejected the call.
    Vxi11DeviceError: The VXI-11 device returned a non-zero error code.
"""

from __future__ import annotations

from typing import Final

DEVICE_ERROR_MESSAGES: Final[dict[int, str]] = {
    0: "No error",
    1: "Syntax error",
    3: "Device not accessible",
    4: "Invalid link identifier",
    5: "Parameter error",
    6: "Channel not established",
    8: "Operation not supported",
    9: "Out of resources",
    11: "Device locked by another link",
    12: "No lock held by this link",
    15: "IO timeout",
    17: "IO error",
    21: "Invalid address",
    23: "Abort",
    29: "Channel already established",
}
"""VXI-11 device error codes mapped to their documented messages."""


class Vxi11Error(Exception):
    """Base class for every error raised by this package."""


class RpcError(Vxi11Error):
    """The ONC RPC layer rejected the call or the reply was malformed."""


class Vxi11DeviceError(Vxi11Error):
    """
    The VXI-11 device returned a non-zero error code.

    Args:
        code: The numeric error code from the reply body.
        operation: The VXI-11 operation that failed, such as ``"create_link"``.

    Attributes:
        code (int): The numeric error code.
        operation (str): The operation that failed.
    """

    def __init__(self, code: int, operation: str) -> None:
        self.code = code
        self.operation = operation
        message = DEVICE_ERROR_MESSAGES.get(code, "Unknown error")
        super().__init__(f"{operation} failed: {code}: {message}")
