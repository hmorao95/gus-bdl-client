"""This module tests the exception classes."""

from __future__ import annotations  # For postponed evaluation of annotations

from gusbdl.exceptions import (
    BDLError,  # For the base error
    BDLHTTPError,  # For the HTTP error
    BlockedError,  # For the blocked-answer error
    NotFoundError,  # For the not-found error
    QuotaExceededError,  # For the quota error
)


def test_hierarchy():
    """This function checks that every package error derives from BDLError; a 404 is an HTTP error."""
    assert issubclass(BDLHTTPError, BDLError)
    assert issubclass(NotFoundError, BDLHTTPError)
    assert issubclass(QuotaExceededError, BDLError)
    assert issubclass(BlockedError, BDLError)


def test_http_error_message_and_attributes():
    """This function checks that the status, URL, detail and API error code are kept."""
    error = BDLHTTPError(400, "https://example.org/x", "bad id", 3)
    assert (error.status_code, error.url, error.detail, error.error_code) == (
        400,
        "https://example.org/x",
        "bad id",
        3,
    )
    assert str(error) == "BDL request to https://example.org/x failed [400]: bad id"
    assert str(BDLHTTPError(502, "https://example.org/x")).endswith("[502]")


def test_quota_hint_in_hours_seconds_or_none():
    """This function checks that the wait is shown in hours, in seconds under an hour, or not at all."""
    assert "Retry in about 6.0 h." in str(QuotaExceededError("full", 21600))
    assert "Retry in 30 s." in str(QuotaExceededError("full", 30))
    error = QuotaExceededError("full")
    assert error.retry_after is None
    assert "Retry" not in str(error)
