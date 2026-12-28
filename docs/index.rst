scietex.vxi11
=============

A hand-rolled, zero-dependency VXI-11 client for Python.

`scietex.vxi11` implements the client side of VXI-11, the ONC RPC protocol that
LXI instruments expose for remote control. The package ships an XDR codec, ONC
RPC v2 over TCP with RFC 5531 record marking, a portmapper lookup and the
VXI-11 core channel. It has no runtime dependency beyond the standard library
and works on Python 3.10 and later, including 3.13 and 3.14 where the standard
library ``xdrlib`` module no longer exists.

Install
-------

.. code-block:: bash

   pip install scietex.vxi11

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

Key facts
---------

- Client only: there is no server side.
- Async only: every operation is a coroutine over asyncio streams.
- Zero runtime dependencies.
- Public exports: ``CoreClient``, ``Vxi11Device``, ``RpcClient``,
  ``RpcError``, ``Vxi11DeviceError``, ``Vxi11Error``, ``get_port``,
  ``__version__``.

Contents
--------

.. toctree::
   :maxdepth: 2

   standard
   implementation
   usage
   api/index
   deviations
   examples
   changelog
