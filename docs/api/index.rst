API reference
=============

The public interface of the package. All names are importable from the
top-level ``scietex.vxi11`` module.

Public exports
--------------

.. autosummary::
   :nosignatures:

   scietex.vxi11.device.Vxi11Device
   scietex.vxi11.core.CoreClient
   scietex.vxi11.rpc.RpcClient
   scietex.vxi11.portmapper.get_port
   scietex.vxi11.errors.Vxi11Error
   scietex.vxi11.errors.RpcError
   scietex.vxi11.errors.Vxi11DeviceError

.. autodata:: scietex.vxi11.__version__

Module-by-module reference
--------------------------

.. toctree::
   :maxdepth: 1

   device
   core
   rpc
   portmapper
   errors
