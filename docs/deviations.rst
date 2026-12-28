Deviations and limits
=====================

Legend
------

.. list-table::
   :header-rows: 1

   * - Status
     - Meaning
   * - Supported
     - Implemented and tested.
   * - Partial
     - Implemented with limits.
   * - Not supported
     - Recognised but not implemented.
   * - Out of scope
     - Not part of a client-only library.

Procedure support
-----------------

.. list-table::
   :header-rows: 1

   * - Procedure
     - Number
     - Status
   * - ``create_link``
     - 10
     - Supported
   * - ``device_write``
     - 11
     - Supported
   * - ``device_read``
     - 12
     - Partial (see read stop conditions below)
   * - ``device_readstb``
     - 13
     - Not supported
   * - ``device_trigger``
     - 14
     - Supported
   * - ``device_clear``
     - 15
     - Supported
   * - ``device_remote``
     - 16
     - Supported
   * - ``device_local``
     - 17
     - Supported
   * - ``device_lock``
     - 18
     - Not supported
   * - ``device_unlock``
     - 19
     - Not supported
   * - ``device_enable_srq``
     - 20
     - Not supported
   * - ``device_docmd``
     - 22
     - Not supported
   * - ``destroy_link``
     - 23
     - Supported
   * - portmapper ``GETPORT``
     - 3
     - Supported

Channels
--------

- **Abort channel** (program ``0x0607B0``, ``device_abort``): not supported.
  The abort port returned by ``create_link`` is discarded.
- **Interrupt channel** (program ``0x0607B1``, ``create_intr_chan`` and
  ``destroy_intr_chan``, SRQ callbacks): not supported.
- **Server side**: out of scope. This package is a client.
- **CLI / entry points**: none. The package defines no console scripts.

Limits and deviations
---------------------

- Client only.
- Async only; no synchronous wrapper.
- TCP only; no UDP or TLS.
- ``AUTH_NULL`` only; no RPC authentication.
- ``RpcClient`` is strictly sequential: one outstanding call, no retry and no
  timeout inside ``call``.
- Timeouts apply only in ``Vxi11Device.open`` and ``get_port``.
- ``Vxi11Device.read`` stops on ``RX_END`` or ``RX_CHR``; ``RX_REQCNT`` is not
  a stop condition.
- ``max_recv_size`` is clamped to 1 MiB.
- ``lock_device`` is never requested by ``Vxi11Device``.
- XDR is limited to ``uint``, ``int``, ``bool``, ``opaque`` and ``string``; no
  fixed-length opaque data, arrays or hyper integers.
- ``get_port`` opens a fresh TCP connection per lookup.
- ``open`` and ``close`` are guarded by an ``asyncio.Lock``; the other methods
  assume a single caller.

Compatibility guidance
----------------------

- **Locking**: this client never locks the device. Another client that holds
  the lock may cause operations to fail with ``Vxi11DeviceError`` code 11
  (device locked by another link).
- **Abort**: there is no way to abort an in-progress operation from this
  package.
- **SRQ**: service requests are not delivered, and ``device_readstb`` is not
  available, so SRQ-based flows need a different client.
- **Status byte**: ``device_readstb`` is not implemented.
- **Device commands**: ``device_docmd`` is not implemented.
