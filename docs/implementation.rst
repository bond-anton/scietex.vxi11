Implementation
==============

Design goals
------------

- **Client only.** The package implements the controlling host, never the
  instrument side.
- **Zero dependencies.** Only the Python standard library is required.
- **Async only.** Every operation is a coroutine over asyncio streams; no
  synchronous wrapper is provided.
- **Small surface.** The codec and RPC layers expose exactly what VXI-11 needs,
  nothing more.

Non-goals include a server, a synchronous API, UDP or TLS transports, and RPC
authentication beyond ``AUTH_NULL``.

Layers
------

.. code-block:: text

   Vxi11Device        high-level device client
        |
   CoreClient         VXI-11 core channel (program 0x0607AF, version 1)
        |
   RpcClient          ONC RPC v2 over asyncio TCP streams
        |
   asyncio streams    StreamReader / StreamWriter

   get_port           portmapper GETPORT lookup (program 100000, version 2)

   xdr                Packer / Unpacker
   record             RFC 5531 record marking
   errors             Vxi11Error / RpcError / Vxi11DeviceError

``Vxi11Device`` builds on ``CoreClient``, which builds on ``RpcClient``, which
reads and writes RFC 5531 records on an asyncio TCP stream. ``get_port`` is a
standalone lookup used during ``open``. The XDR codec, record marking and error
hierarchy sit under the RPC layer.

Module responsibilities
-----------------------

.. list-table::
   :header-rows: 1

   * - Module
     - Responsibility
   * - ``core``
     - The VXI-11 core channel: ``CoreClient`` and the procedure constants.
   * - ``device``
     - The high-level ``Vxi11Device`` client.
   * - ``rpc``
     - ONC RPC v2 call/reply over an asyncio stream.
   * - ``portmapper``
     - ``get_port`` and the portmapper constants.
   * - ``record``
     - RFC 5531 record marking.
   * - ``xdr``
     - The XDR ``Packer`` and ``Unpacker``.
   * - ``errors``
     - ``Vxi11Error``, ``RpcError``, ``Vxi11DeviceError``.
   * - ``version``
     - ``__version__``.

Request lifecycle
-----------------

1. ``Vxi11Device.open`` calls ``get_port`` to resolve the core channel port.
2. It opens a TCP connection to that port and constructs a ``CoreClient``.
3. ``CoreClient.create_link`` returns a link identifier, the abort port and the
   maximum receive size.
4. Each operation (``write``, ``read``, ``clear``, and so on) encodes its
   arguments with the XDR ``Packer`` and calls one procedure through
   ``RpcClient``.
5. ``RpcClient`` frames the call as one record, awaits the reply record, then
   validates the reply header.
6. ``CoreClient`` decodes the reply body with the XDR ``Unpacker`` and raises
   ``Vxi11DeviceError`` on a non-zero error code.
7. ``Vxi11Device.close`` calls ``destroy_link`` and closes the connection.

High-level behaviour
--------------------

- ``open`` and ``close`` are guarded by an ``asyncio.Lock``; the other methods
  assume a single caller.
- ``max_recv_size`` is clamped to 1 MiB (``DEFAULT_MAX_RECV_SIZE``).
- ``read`` stops when the device reports ``RX_END`` or ``RX_CHR``;
  ``RX_REQCNT`` alone is not a stop condition.
- ``query`` is ``write`` followed by ``read``.
- The device is never locked: ``lock_device`` is left at its default of
  ``False``.
- Timeouts are applied only in ``Vxi11Device.open`` and ``get_port``. The RPC
  calls themselves have no internal timeout or retry.

Error hierarchy
---------------

.. code-block:: text

   Exception
     Vxi11Error            base class for every package error
       RpcError            the RPC layer rejected the call or the reply was malformed
       Vxi11DeviceError    the device returned a non-zero error code

``Vxi11DeviceError`` carries ``.code`` and ``.operation``. See :doc:`api/errors`.

Public exports
--------------

``CoreClient``, ``Vxi11Device``, ``RpcClient``, ``RpcError``,
``Vxi11DeviceError``, ``Vxi11Error``, ``get_port`` and ``__version__``. See
:doc:`api/index`.
