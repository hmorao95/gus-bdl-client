"""A typed Python wrapper for the Statistics Poland (GUS) Local Data Bank (BDL) API."""

from __future__ import annotations

# Re-export the public surface so callers can do `from gusbdl import BDLClient`
# without reaching into the private submodules.
from gusbdl.client import (
    ANONYMOUS_LIMIT,
    ATTRIBUTES,
    MISSING_ATTRIBUTES,
    REGISTERED_LIMIT,
    BDLClient,
    parse_years,
    teryt_code,
)
from gusbdl.exceptions import (
    BDLError,
    BDLHTTPError,
    BlockedError,
    NotFoundError,
    QuotaExceededError,
)

# Keep in sync with [project.version] in pyproject.toml and CITATION.cff.
__version__ = "0.1.0"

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
