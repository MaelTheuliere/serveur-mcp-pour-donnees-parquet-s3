"""The single error type tools and services raise."""

from enum import StrEnum

from fastmcp.exceptions import ToolError


class ErrorCode(StrEnum):
    INVALID_INPUT = "INVALID_INPUT"
    INVALID_QUERY = "INVALID_QUERY"
    NOT_FOUND = "NOT_FOUND"
    TIMEOUT = "TIMEOUT"


class AppToolError(ToolError):
    """A failure the caller is meant to read and act on.

    Subclasses ToolError, so the message survives `mask_error_details`: every other exception is a bug
    and reaches the caller only as a generic message.
    """

    def __init__(self, code: ErrorCode, message: str, retryable: bool = False) -> None:
        self.code = code
        self.retryable = retryable
        marker = f"{code}, retryable" if retryable else code
        super().__init__(f"[{marker}] {message}")


__all__ = ["AppToolError", "ErrorCode"]
