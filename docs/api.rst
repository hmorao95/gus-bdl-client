API reference
=============

Client
------

.. autoclass:: gusbdl.BDLClient
   :members:
   :undoc-members:
   :show-inheritance:
   :inherited-members:
   :exclude-members: distribution, project_url, default_base_url,
      default_timeout, rate_limit, default_rate, throttle_key, retry_policy,
      logger, error_class, key_env, key_params, key_required,
      key_header, missing_key_message, response_encoding, default_cache_ttl,
      force_user_agent

Helpers and constants
---------------------

.. automodule:: gusbdl.codes

.. autofunction:: gusbdl.teryt_code

.. autofunction:: gusbdl.parse_years

.. autodata:: gusbdl.client.ANONYMOUS_LIMIT
   :no-value:

.. autodata:: gusbdl.client.REGISTERED_LIMIT
   :no-value:

.. autodata:: gusbdl.codes.ATTRIBUTES
   :no-value:

.. autodata:: gusbdl.codes.MISSING_ATTRIBUTES
   :no-value:

.. autodata:: gusbdl.client.TIDY_DIMS

.. autodata:: gusbdl.codes.LEVELS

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

.. autofunction:: gusbdl.cli.main

.. autofunction:: gusbdl.cli.cli
