"""Client identity for rate limiting."""

from fastmcp.server.dependencies import get_http_request
from fastmcp.server.middleware.middleware import MiddlewareContext

UNKNOWN_CLIENT = "unknown"


def resolve_client_host(_context: MiddlewareContext) -> str:
    """Rate-limit key. Only as trustworthy as `trusted_proxy_hosts`: widen that and a caller can forge it."""
    try:
        client = get_http_request().client
    except RuntimeError:
        client = None
    return UNKNOWN_CLIENT if client is None else client.host
