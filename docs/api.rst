API reference
=============

Client
------

.. autoclass:: gusbdl.BDLClient
   :members:
   :undoc-members:
   :show-inheritance:

Helpers and constants
---------------------

.. autofunction:: gusbdl.teryt_code

.. autofunction:: gusbdl.parse_years

.. autodata:: gusbdl.client.ANONYMOUS_LIMIT
   :no-value:

.. autodata:: gusbdl.client.REGISTERED_LIMIT
   :no-value:

.. autodata:: gusbdl.client.ATTRIBUTES
   :no-value:

.. autodata:: gusbdl.client.MISSING_ATTRIBUTES
   :no-value:

.. autodata:: gusbdl.client.TIDY_DIMS

.. autodata:: gusbdl.client.LEVELS

Exceptions
----------

.. autoexception:: gusbdl.BDLError
   :show-inheritance:

.. autoexception:: gusbdl.BDLHTTPError
   :show-inheritance:

.. autoexception:: gusbdl.NotFoundError
   :show-inheritance:

.. autoexception:: gusbdl.QuotaExceededError
   :show-inheritance:

.. autoexception:: gusbdl.BlockedError
   :show-inheritance:

Command line
------------

.. autofunction:: gusbdl.__main__.main

.. autofunction:: gusbdl.__main__.cli
