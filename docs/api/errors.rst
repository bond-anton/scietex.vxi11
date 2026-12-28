Errors
======

.. autoclass:: scietex.vxi11.errors.Vxi11Error
   :members:
   :undoc-members:
   :show-inheritance:

.. autoclass:: scietex.vxi11.errors.RpcError
   :members:
   :undoc-members:
   :show-inheritance:

.. autoclass:: scietex.vxi11.errors.Vxi11DeviceError
   :members:
   :undoc-members:
   :show-inheritance:

Hierarchy
---------

.. code-block:: text

   Exception
     Vxi11Error            base class for every package error
       RpcError            RPC layer rejection or malformed reply
       Vxi11DeviceError    non-zero device error code

Attributes
----------

``Vxi11DeviceError`` adds two attributes:

- ``code``: the numeric error code from the reply body.
- ``operation``: the VXI-11 operation that failed, such as ``"create_link"``.
