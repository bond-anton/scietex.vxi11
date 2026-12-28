# scietex.vxi11

A hand-rolled, zero-dependency VXI-11 client for Python.

VXI-11 is the ONC RPC protocol that LXI instruments expose for remote control.
This package implements the client side from scratch: an XDR codec, ONC RPC v2
over TCP with RFC 5531 record marking, a portmapper lookup and the VXI-11 core
channel. It has no runtime dependency beyond the standard library and works on
Python 3.10 and later, including 3.13 and 3.14 where the standard library
`xdrlib` module no longer exists.

## Install

```bash
pip install scietex.vxi11
```

## Usage

```python
import asyncio

from scietex.vxi11 import Vxi11Device


async def main() -> None:
    device = Vxi11Device("192.168.10.5")
    await device.open()
    try:
        print(await device.query(b"*IDN?\n"))
    finally:
        await device.close()


asyncio.run(main())
```

`Vxi11Device` resolves the core channel port through the portmapper, creates a
link to the device name (`inst0` by default) and keeps one TCP connection for
its lifetime. `write` splits data into blocks no larger than the device's
maximum receive size; `read` continues until the device signals the end of the
message.

## API

| Name | Purpose |
| --- | --- |
| `Vxi11Device` | High-level device client: `open`, `close`, `write`, `read`, `query`, `clear`, `trigger`, `remote`, `local`. |
| `CoreClient` | VXI-11 core channel: `create_link`, `device_write`, `device_read`, `device_clear`, `device_trigger`, `device_remote`, `device_local`, `destroy_link`. |
| `RpcClient` | ONC RPC v2 client over an asyncio stream. |
| `get_port` | Portmapper `GETPORT` lookup for an RPC program. |
| `Vxi11Error` | Base class for every error raised by the package. |
| `RpcError` | The ONC RPC layer rejected the call or the reply was malformed. |
| `Vxi11DeviceError` | The VXI-11 device returned a non-zero error code. |

## Documentation

Full documentation, built with Sphinx, lives in [`docs/`](docs/): protocol
overview, implementation notes, usage, API reference and known deviations.
Runnable examples live in [`examples/`](examples/).

## Tests

```bash
pytest
```

Hardware tests are deselected unless `RUN_HARDWARE_TESTS=1` is set. They connect
to `VXI11_HOST` (default `192.168.10.5`) and open `VXI11_DEVICE` (default
`inst0`).

## License

MIT
