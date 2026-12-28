"""Shared pytest configuration for the VXI-11 tests.

Every test module imports the package through ``src`` when pytest runs from a
source checkout and falls back to the installed distribution otherwise. The shim
lives in each module because the import has to happen before collection:

    try:
        from src.scietex.vxi11... import ...
    except ImportError:
        from scietex.vxi11... import ...

The ``hardware`` marker is deselected unless ``RUN_HARDWARE_TESTS=1`` is set, so
a checkout without a reachable instrument still reports a clean run.
"""

import os

import pytest


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    """Deselect hardware tests unless the operator opted in."""
    if os.environ.get("RUN_HARDWARE_TESTS") == "1":
        return
    kept = [item for item in items if "hardware" not in item.keywords]
    deselected = [item for item in items if "hardware" in item.keywords]
    if deselected:
        config.hook.pytest_deselected(items=deselected)
        items[:] = kept


@pytest.fixture(scope="session")
def vxi11_host() -> str:
    """Return the host the hardware tests connect to."""
    return os.environ.get("VXI11_HOST", "192.168.10.5")


@pytest.fixture(scope="session")
def vxi11_device() -> str:
    """Return the VXI-11 device name the hardware tests open."""
    return os.environ.get("VXI11_DEVICE", "inst0")
