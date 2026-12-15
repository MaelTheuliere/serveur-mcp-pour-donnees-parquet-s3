"""Read the parquet file into memory, from S3, HTTP(S) or the local disk."""

import logging
from dataclasses import dataclass

import httpx
import pyarrow as pa
import pyarrow.fs as pafs
import pyarrow.parquet as pq

logger = logging.getLogger(__name__)

# The columns the tools rely on. A file without them would make every tool fail at its first call,
# so the server refuses to start instead.
REQUIRED_COLUMNS = frozenset(
    {
        "chapitre",
        "tableau",
        "titre",
        "page",
        "source",
        "ligne_groupe",
        "ligne",
        "colonne_groupe",
        "colonne",
        "periode",
        "valeur",
        "valeur_publiee",
        "unite",
        "note",
    }
)


@dataclass(frozen=True)
class S3Options:
    endpoint: str
    region: str
    anonymous: bool
    scheme: str = "https"
    access_key: str | None = None
    secret_key: str | None = None
    session_token: str | None = None


def _s3_filesystem(options: S3Options) -> pafs.S3FileSystem:
    kwargs: dict = {"endpoint_override": options.endpoint, "region": options.region, "scheme": options.scheme}
    if options.anonymous:
        kwargs["anonymous"] = True
    elif options.access_key and options.secret_key:
        kwargs |= {
            "access_key": options.access_key,
            "secret_key": options.secret_key,
            "session_token": options.session_token,
        }
    # Otherwise the AWS SDK default chain (environment variables, profile...) is used.
    return pafs.S3FileSystem(**kwargs)


def read_parquet(uri: str, s3: S3Options, timeout_seconds: float) -> pa.Table:
    """Return the whole file as an Arrow table. The dataset is small (a few thousand rows)."""
    if uri.startswith("s3://"):
        logger.info("Reading parquet from S3 (%s): %s", s3.endpoint, uri)
        table = pq.read_table(uri.removeprefix("s3://"), filesystem=_s3_filesystem(s3))
    elif uri.startswith(("http://", "https://")):
        logger.info("Reading parquet over HTTP: %s", uri)
        response = httpx.get(uri, timeout=timeout_seconds, follow_redirects=True)
        response.raise_for_status()
        table = pq.read_table(pa.BufferReader(response.content))
    else:
        logger.info("Reading parquet from disk: %s", uri)
        table = pq.read_table(uri)

    missing = REQUIRED_COLUMNS - set(table.column_names)
    if missing:
        raise ValueError(f"The parquet file at {uri} lacks the columns {sorted(missing)}")
    logger.info("Loaded %d rows, %d columns", table.num_rows, table.num_columns)
    return table
