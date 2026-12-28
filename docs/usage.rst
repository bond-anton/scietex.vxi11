Usage
=====

Installation and import
-----------------------

.. code-block:: bash

   pip install scietex.vxi11

.. code-block:: python

   from scietex.vxi11 import Vxi11Device

Quick start
-----------

.. code-block:: python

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

Connection lifecycle
--------------------

``Vxi11Device`` owns one TCP connection for its lifetime. ``open`` resolves the
core channel port through the portmapper, opens the connection and creates a
link to the device name (``inst0`` by default). ``close`` destroys the link and
closes the connection; it is safe to call more than once.

Properties
----------

- ``is_open``: whether the device holds an open link.
- ``host``: the host the device connects to.
- ``device``: the VXI-11 device name.
- ``max_recv_size``: the largest block the device accepts in one read or write.

Write, read and query
---------------------

``write`` splits data into blocks no larger than ``max_recv_size``; only the
last block carries ``OP_FLAG_END``. ``read`` reads one response, continuing
until the device signals the end of the message (``RX_END`` or ``RX_CHR``) or
the byte budget is spent. ``query`` is ``write`` followed by ``read``.

All three methods work in ``bytes``: encode commands and decode responses
yourself.

.. code-block:: python

   await device.write(b"*IDN?\n")
   response = await device.read(max_bytes=256)
   print(response.decode(errors="replace"))

No terminator is added for you. If the device expects a newline-terminated
command, include the ``\n`` in the bytes. ``read`` waits for data until the
device responds or the connection times out, so calling it after a command that
produces no output blocks.

Device control methods
----------------------

``clear``, ``trigger``, ``remote`` and ``local`` act on the instrument, not
just on the client connection:

- ``clear`` aborts pending operations and discards buffered output.
- ``trigger`` starts a device-specific triggered action.
- ``remote`` puts the instrument into remote control mode.
- ``local`` returns it to local (front-panel) control.

Run these only against a device you intend to control.

Low-level core channel
----------------------

``CoreClient`` drives the VXI-11 core channel directly. Resolve the port with
``get_port``, open a connection and build a ``CoreClient`` from the streams:

.. code-block:: python

   import asyncio

   from scietex.vxi11 import CoreClient, get_port

   port = await get_port(host, 0x0607AF, 1)
   reader, writer = await asyncio.open_connection(host, port)
   core = CoreClient(reader, writer)
   link, abort_port, max_recv_size = await core.create_link(
       client_id, device="inst0"
   )
   try:
       await core.device_write(link, b"*IDN?")
       _reason, response = await core.device_read(link, max_recv_size)
   finally:
       await core.destroy_link(link)

``create_link`` returns the abort port, but this package does not implement the
abort channel, so the value is discarded.

Error handling
--------------

Catch ``Vxi11Error`` for anything the package raises. ``Vxi11DeviceError`` adds
``.code`` and ``.operation``:

.. code-block:: python

   try:
       await device.query(b"*IDN?")
   except Vxi11DeviceError as exc:
       print(exc.code, exc.operation)
   except Vxi11Error:
       raise

``RpcError`` means the ONC RPC layer rejected the call or the reply was
malformed. ``OSError`` means the connection could not be established.

Concurrency and timeouts
------------------------

- Every method is a coroutine; call it from an asyncio application.
- ``open`` and ``close`` are guarded by an ``asyncio.Lock``; other methods
  assume a single caller. Do not call ``write`` or ``read`` concurrently from
  multiple tasks without your own synchronization.
- Timeouts apply only in ``open`` and ``get_port``. A hung ``read`` waits for
  the device or the connection, not a deadline.
- The device is never locked for you; ``lock_device`` stays ``False``.

See :doc:`examples` for runnable scripts.
