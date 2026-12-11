"""Tests for the exception classes."""

from __future__ import annotations

from gusbdl.exceptions import (
    BDLError,
    BDLHTTPError,
    BlockedError,
    NotFoundError,
    QuotaExceededError,
)


def test_hierarchy():
    """Every package error derives from BDLError; a 404 is an HTTP error."""
    assert issubclass(BDLHTTPError, BDLError)
    assert issubclass(NotFoundError, BDLHTTPError)
    assert issubclass(QuotaExceededError, BDLError)
    assert issubclass(BlockedError, BDLError)


def test_http_error_message_and_attributes():
    """The status, URL, detail and API error code are kept."""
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
    """The wait is shown in hours, in seconds under an hour, or not at all."""
    assert "Retry in about 6.0 h." in str(QuotaExceededError("full", 21600))
    assert "Retry in 30 s." in str(QuotaExceededError("full", 30))
    error = QuotaExceededError("full")
    assert error.retry_after is None
    assert "Retry" not in str(error)
