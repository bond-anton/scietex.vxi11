# Examples

Standalone scripts that exercise the `scietex.vxi11` package against a VXI-11
instrument. Each script parses its own arguments and can be run directly.

## Prerequisites

- Python 3.10 or later.
- The package importable, either installed in editable mode:

  ```bash
  pip install -e .
  ```

  or resolved through `PYTHONPATH=src`:

  ```bash
  PYTHONPATH=src python examples/01_basic_query.py 192.168.10.5
  ```

## Running

```bash
python examples/<script>.py <host> [options]
```

Payloads passed to `write`, `read`, `query` are application-level data (for
example SCPI commands such as `*IDN?`). VXI-11 is a transport-level protocol:
it carries bytes without interpreting or terminating them. `query` writes the
bytes as given and reads one response; no newline or other terminator is added.

## Examples

| Script | Purpose | Command | Side effects |
| --- | --- | --- | --- |
| `01_basic_query.py` | Open a device, send `*IDN?`, print the response. | `python examples/01_basic_query.py <host>` | None beyond the query itself. |
| `02_write_read.py` | Send explicit bytes and read one response separately. | `python examples/02_write_read.py <host> --command "*IDN?"` | None beyond the command. |
| `03_device_control.py` | Send clear, trigger, remote or local to the device. | `python examples/03_device_control.py <host> --action clear` | Changes instrument state; clear discards pending output. |
| `04_low_level_core.py` | Resolve the core port and drive `CoreClient` directly. | `python examples/04_low_level_core.py <host>` | None beyond the query itself. |
| `05_error_handling.py` | Show how the error hierarchy surfaces failures. | `python examples/05_error_handling.py <host>` | None beyond the query itself. |
| `06_cli.py` | Small subcommand CLI over the device methods. | `python examples/06_cli.py <host> query "*IDN?"` | Depends on the chosen subcommand. |

## Safety

`clear`, `trigger`, `remote` and `local` act on the instrument, not just on the
client connection:

- `clear` aborts pending operations and discards buffered output.
- `trigger` starts a device-specific triggered action.
- `remote` puts the instrument into remote control mode.
- `local` returns the instrument to local (front-panel) control.

Run these only against a device you intend to control. `read` waits for data
until the device responds or the timeout elapses, so calling it after a command
that produces no output will block until the connection times out.
