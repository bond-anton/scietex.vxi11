"""Hardware tests against a reachable VXI-11 instrument.

These tests are deselected unless ``RUN_HARDWARE_TESTS=1`` is set. They connect
to the host in ``VXI11_HOST`` (default ``192.168.10.5``) and open the device
name in ``VXI11_DEVICE`` (default ``inst0``).
"""

import pytest

try:
    from src.scietex.vxi11 import Vxi11Device
except ImportError:
    from scietex.vxi11 import Vxi11Device


@pytest.mark.hardware
@pytest.mark.asyncio
async def test_identify_over_vxi11(vxi11_host: str, vxi11_device: str) -> None:
    device = Vxi11Device(vxi11_host, vxi11_device)
    await device.open()
    try:
        reply = await device.query(b"*IDN?\n")
    finally:
        await device.close()

    assert reply.endswith(b"\n")
    assert b"UT8806" in reply


@pytest.mark.hardware
@pytest.mark.asyncio
async def test_measure_over_vxi11(vxi11_host: str, vxi11_device: str) -> None:
    device = Vxi11Device(vxi11_host, vxi11_device)
    await device.open()
    try:
        reply = await device.query(b"MEAS:VOLT:DC?\n")
    finally:
        await device.close()

    assert reply.endswith(b"\n")
    float(reply)
