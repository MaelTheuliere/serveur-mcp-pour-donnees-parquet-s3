"""Startup and shutdown: load the parquet file once, close the database at the end."""

import logging
from collections.abc import AsyncIterator
from typing import Any

import anyio
from fastmcp import FastMCP
from fastmcp.server.lifespan import Lifespan, lifespan

from .services.annuaire_service import AnnuaireService
from .services.loader import S3Options, read_parquet
from .settings import Settings

logger = logging.getLogger(__name__)


def _secret(value) -> str | None:
    return value.get_secret_value() if value is not None else None


def build_service(settings: Settings) -> AnnuaireService:
    s3 = S3Options(
        endpoint=settings.s3_endpoint,
        region=settings.s3_region,
        anonymous=settings.s3_anonymous,
        scheme=settings.s3_scheme,
        access_key=_secret(settings.aws_access_key_id),
        secret_key=_secret(settings.aws_secret_access_key),
        session_token=_secret(settings.aws_session_token),
    )
    table = read_parquet(settings.data_uri, s3, settings.data_load_timeout_seconds)
    return AnnuaireService(
        table=table,
        source_uri=settings.data_uri,
        threads=settings.duckdb_threads,
        memory_limit=settings.duckdb_memory_limit,
        query_timeout_seconds=settings.query_timeout_seconds,
    )


def build_lifespan(settings: Settings) -> Lifespan:
    @lifespan
    async def app_lifespan(_server: FastMCP[Any]) -> AsyncIterator[dict[str, Any]]:
        # A failed load stops the server: an MCP endpoint with no data behind it is worse than none,
        # and Kubernetes restarts the pod and reports the crash.
        service = await anyio.to_thread.run_sync(build_service, settings)
        try:
            yield {"annuaire_service": service}
        finally:
            service.close()

    return app_lifespan
