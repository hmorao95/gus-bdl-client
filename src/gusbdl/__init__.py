"""This module provides a typed Python wrapper for the Statistics Poland (GUS) Local Data Bank (BDL) API."""

from __future__ import annotations  # For postponed evaluation of annotations

# Re-export the public surface so callers can do `from gusbdl import BDLClient`
# without reaching into the private submodules.
from gusbdl.client import (
    ANONYMOUS_LIMIT,  # For re-exporting the anonymous limit
    REGISTERED_LIMIT,  # For re-exporting the registered limit
    BDLClient,  # For re-exporting the client
)
from gusbdl.codes import (
    ATTRIBUTES,  # For re-exporting the attribute table
    MISSING_ATTRIBUTES,  # For re-exporting the missing flags
    parse_years,  # For re-exporting the year parser
    teryt_code,  # For re-exporting the TERYT helper
)
from gusbdl.exceptions import (
    BDLError,  # For re-exporting the base error
    BDLHTTPError,  # For re-exporting the HTTP error
    BlockedError,  # For re-exporting the blocked-answer error
    NotFoundError,  # For re-exporting the not-found error
    QuotaExceededError,  # For re-exporting the quota error
)

# Keep in sync with [project.version] in pyproject.toml and CITATION.cff.
__version__ = "0.3.0"

# __all__ defines the supported API and what `from gusbdl import *` exposes.
__all__ = [
    "ANONYMOUS_LIMIT",
    "ATTRIBUTES",
    "MISSING_ATTRIBUTES",
    "REGISTERED_LIMIT",
    "BDLClient",
    "BDLError",
    "BDLHTTPError",
    "BlockedError",
    "NotFoundError",
    "QuotaExceededError",
    "__version__",
    "parse_years",
    "teryt_code",
]
