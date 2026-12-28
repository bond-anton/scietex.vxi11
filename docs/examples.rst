Examples
========

Runnable scripts that exercise the package against a VXI-11 instrument. The
scripts live in ``examples/``.

Prerequisites
-------------

- Python 3.10 or later.
- The package importable, either installed in editable mode:

  .. code-block:: bash

     pip install -e .

  or resolved through ``PYTHONPATH``:

  .. code-block:: bash

     PYTHONPATH=src python examples/01_basic_query.py 192.168.10.5

Every script takes a host argument and runs as a single asyncio program:

.. code-block:: bash

   python examples/<script>.py <host> [options]

Overview
--------

.. list-table::
   :header-rows: 1

   * - Script
     - Purpose
     - Command
   * - ``01_basic_query.py``
     - Open a device, send ``*IDN?``, print the response.
     - ``python examples/01_basic_query.py <host>``
   * - ``02_write_read.py``
     - Write explicit bytes and read one response separately.
     - ``python examples/02_write_read.py <host> --command "*IDN?"``
   * - ``03_device_control.py``
     - Send clear, trigger, remote or local.
     - ``python examples/03_device_control.py <host> --action clear``
   * - ``04_low_level_core.py``
     - Resolve the core port and drive ``CoreClient`` directly.
     - ``python examples/04_low_level_core.py <host>``
   * - ``05_error_handling.py``
     - Show how the error hierarchy surfaces failures.
     - ``python examples/05_error_handling.py <host>``
   * - ``06_cli.py``
     - Small subcommand CLI over the device methods.
     - ``python examples/06_cli.py <host> query "*IDN?"``

01_basic_query.py
-----------------

.. literalinclude:: ../examples/01_basic_query.py
   :language: python

02_write_read.py
----------------

Sends explicit bytes with ``write`` and reads one response with ``read``,
showing that ``query`` is the two combined. See ``examples/02_write_read.py``.

03_device_control.py
--------------------

Sends a device-control operation selected by ``--action``. These operations
change instrument state. See ``examples/03_device_control.py``.

04_low_level_core.py
--------------------

.. literalinclude:: ../examples/04_low_level_core.py
   :language: python

05_error_handling.py
--------------------

Shows ``Vxi11DeviceError.code`` and ``.operation``, with a distinct exit code
per error class. See ``examples/05_error_handling.py``.

06_cli.py
---------

A subcommand CLI over ``Vxi11Device``. See ``examples/06_cli.py``.

Safety
------

``clear``, ``trigger``, ``remote`` and ``local`` act on the instrument, not
just on the connection. Run them only against a device you intend to control.
``read`` waits until the device responds or the connection times out, so
calling it after a command that produces no output blocks.
