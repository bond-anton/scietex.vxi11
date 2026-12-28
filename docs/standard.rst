The VXI-11 protocol
===================

VXI-11 is the remote-control protocol that LXI instruments expose over TCP. It
is built on ONC RPC: the wire format is XDR, the transport is TCP with RFC 5531
record marking, and program numbers are resolved through the portmapper.

Client and server roles
-----------------------

A VXI-11 *client* is the controlling host; a VXI-11 *server* runs inside the
instrument. The client creates a *link* to a *device* on the server, then
writes and reads bytes over that link. The server owns the instrument and
carries the application payloads; the client never interprets them.

Application payloads are separate from VXI-11
---------------------------------------------

VXI-11 is a transport-level protocol. The bytes that travel over a link are
application data, most often SCPI commands and responses such as ``*IDN?``.
VXI-11 carries these bytes without interpreting or terminating them: a client
that wants a newline-terminated command must include the newline itself.

Channels
--------

VXI-11 defines three RPC programs, each an independent channel with its own
port:

.. list-table::
   :header-rows: 1

   * - Channel
     - Program
     - Version
     - Purpose
   * - Core
     - ``0x0607AF``
     - 1
     - Create links and move bytes.
   * - Abort
     - ``0x0607B0``
     - 1
     - Abort an in-progress operation on a link.
   * - Interrupt
     - ``0x0607B1``
     - 1
     - Deliver service-request (SRQ) callbacks to the client.

The channels are found through the portmapper, an ONC RPC service (program
``100000``, version 2) that listens on TCP port 111 and maps a program number
to the port it is served on. The client asks the portmapper for the core
channel port instead of assuming a conventional value.

Underlying standards
--------------------

- **ONC RPC v2** (RFC 5531): the call/reply message format and procedure
  dispatch.
- **XDR** (RFC 4506): the big-endian, four-byte-aligned data encoding.
- **RFC 5531 record marking**: message framing over TCP, where a four-byte
  fragment header carries a length and a last-fragment bit.
- **Portmapper**: program ``100000`` version 2, procedure ``GETPORT``, on TCP
  port 111.

Link lifecycle
--------------

A client opens a TCP connection to the core channel, calls ``create_link`` with
a client identifier and a device name, and receives a link identifier, an abort
port and the server's maximum receive size. Bytes then move over the link with
``device_write`` and ``device_read``. When done, the client calls
``destroy_link`` and closes the connection.

Procedures
----------

The VXI-11 core channel defines these procedures:

.. list-table::
   :header-rows: 1

   * - Number
     - Name
     - Purpose
   * - 10
     - ``create_link``
     - Create a link to one device.
   * - 11
     - ``device_write``
     - Write bytes to the device.
   * - 12
     - ``device_read``
     - Read bytes from the device.
   * - 13
     - ``device_readstb``
     - Read the device status byte.
   * - 14
     - ``device_trigger``
     - Send a device trigger.
   * - 15
     - ``device_clear``
     - Send a device clear.
   * - 16
     - ``device_remote``
     - Enter remote control mode.
   * - 17
     - ``device_local``
     - Return to local control.
   * - 18
     - ``device_lock``
     - Lock the device for this link.
   * - 19
     - ``device_unlock``
     - Release a lock held by this link.
   * - 20
     - ``device_enable_srq``
     - Enable or disable SRQ delivery.
   * - 22
     - ``device_docmd``
     - Execute a device-specific command.
   * - 23
     - ``destroy_link``
     - Destroy a link.

Abort and interrupt channels
----------------------------

The abort channel (program ``0x0607B0``) carries ``device_abort``, which stops
an in-progress operation on a link. The interrupt channel (program
``0x0607B1``) carries ``create_intr_chan`` and ``destroy_intr_chan``, which set
up a callback channel the server uses to deliver SRQ events. A client that does
not implement these channels ignores the abort port returned by ``create_link``
and does not receive SRQ callbacks.

Read reason codes and flags
---------------------------

``device_read`` returns both a reason bitmask and the bytes read. The reason
codes explain why the read returned:

.. list-table::
   :header-rows: 1

   * - Bit
     - Name
     - Meaning
   * - 1
     - ``RX_REQCNT``
     - The requested byte count was reached.
   * - 2
     - ``RX_CHR``
     - A termination character was matched.
   * - 4
     - ``RX_END``
     - The device signalled the end of the message.

Write and read calls carry operation flags. ``OP_FLAG_END`` marks the last
block of a write, ``OP_FLAG_TERMCHAR_SET`` enables a termination character on a
read, and ``OP_FLAG_WAIT_BLOCK`` requests a blocked read.

The implementation section maps these procedures and channels onto the
:mod:`scietex.vxi11` modules; the deviations section lists what is not
implemented.
