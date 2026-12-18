"""This module defines the exception types raised by the :mod:`gusbdl` package."""

from __future__ import annotations  # For postponed evaluation of annotations

# Seconds in an hour: longer waits are shown in hours.
_HOUR = 3600.0


class BDLError(Exception):
    """This class is the base class for all errors raised by this package."""


class BDLHTTPError(BDLError):
    """This class is the error raised when the BDL API answers with a non-success status code."""

    def __init__(
        self,
        status_code: int,
        url: str,
        message: str = "",
        error_code: int | None = None,
    ) -> None:
        """
        This method stores request context alongside the human-readable message.

        Args:
            status_code: HTTP status code returned by the API.
            url: URL that produced the error (it never holds the API key,
                which travels in a header).
            message: Detail from the response body (the API's
                ``errorResult``), if any.
            error_code: The API's numeric ``errorCode``, if it sent one (for
                example ``3`` for an unknown id, ``8`` for an out-of-range
                parameter).
        """
        # Kept as attributes so callers can branch on them programmatically
        # instead of parsing the formatted message.
        self.status_code = status_code
        self.url = url
        self.detail = message
        self.error_code = error_code
        # Only append the body detail when there is one, to avoid a dangling ": ".
        detail = f": {message}" if message else ""
        super().__init__(f"BDL request to {url} failed [{status_code}]{detail}")


class NotFoundError(BDLHTTPError):
    """This class is the error raised when the requested subject, variable or unit does not exist."""


class QuotaExceededError(BDLError):
    """
    This class is the error raised when the API refuses a request because a request quota is used up.

    The BDL counts requests per second, 15 minutes, 12 hours and 7 days, per
    user (or per address, for anonymous use). When one is used up it answers
    HTTP 429 with a ``Retry-After`` that can be hours long; the client does not
    wait that out.
    """

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        """
        This method records the API's message and how long it asks to wait.

        Args:
            message: The API's ``errorResult``, such as "API calls quota
                exceeded! Maximum admitted 1000 per 12 h.".
            retry_after: Seconds until the quota frees up, from the
                ``Retry-After`` header, or ``None`` if it sent none.
        """
        self.retry_after = retry_after
        hint = ""
        if retry_after is not None:
            hint = f" Retry in about {retry_after / _HOUR:.1f} h."
            if retry_after < _HOUR:
                hint = f" Retry in {retry_after:.0f} s."
        super().__init__(
            f"BDL request quota exceeded: {message}{hint} A free API key "
            "(GUS_BDL_CLIENT_ID) raises the limits."
        )


class BlockedError(BDLError):
    """
    This class is the error raised when the API answers with an HTML page instead of JSON.

    That is a bot challenge, a block or a maintenance page. The client never
    tries to get past it.
    """
