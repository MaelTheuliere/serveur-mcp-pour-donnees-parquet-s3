"""Every value this server can be configured with (read from the environment or a `.env` file)."""

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # HTTP server ------------------------------------------------------------------------------------------------------
    mcp_host: str = "0.0.0.0"
    mcp_port: int = 8000
    # JSON list of the hostnames clients use to reach this server, checked against the Host header.
    # "*" accepts any host, which disables the check.
    allowed_hosts: list[str] = ["*"]
    # JSON list of browser origins allowed to call the server. Empty rejects every cross-origin browser request.
    allowed_origins: list[str] = []
    # Peers whose X-Forwarded-For header is believed. Widening this lets callers forge their own address.
    trusted_proxy_hosts: list[str] = ["127.0.0.1"]

    # Data source ------------------------------------------------------------------------------------------------------
    # Where the parquet file lives. Three forms are accepted:
    #   s3://bucket/path/file.parquet          read with the S3 settings below (MinIO SSPCloud by default)
    #   https://host/path/file.parquet         plain HTTP GET (e.g. a public file in a `diffusion/` folder)
    #   /local/path/file.parquet               a file on disk (local development, tests)
    data_uri: str

    # SSPCloud's Onyxia services inject AWS_S3_ENDPOINT, AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY,
    # AWS_SESSION_TOKEN and AWS_DEFAULT_REGION, so those names are read as-is.
    s3_endpoint: str = Field(
        default="minio.lab.sspcloud.fr",
        validation_alias=AliasChoices("S3_ENDPOINT", "AWS_S3_ENDPOINT"),
    )
    s3_region: str = Field(default="us-east-1", validation_alias=AliasChoices("S3_REGION", "AWS_DEFAULT_REGION"))
    # Anonymous read: right for an object that is publicly readable (SSPCloud `<user>/diffusion/...`),
    # and the only option that does not need credentials that expire.
    s3_anonymous: bool = False
    # "http" only for a local S3 emulator.
    s3_scheme: str = "https"
    aws_access_key_id: SecretStr | None = None
    aws_secret_access_key: SecretStr | None = None
    aws_session_token: SecretStr | None = None
    data_load_timeout_seconds: float = 120.0

    # DuckDB -----------------------------------------------------------------------------------------------------------
    duckdb_threads: int = 2
    duckdb_memory_limit: str = "512MB"
    # Wall-clock budget of any single query, the free SQL tool included.
    query_timeout_seconds: float = 10.0

    # Tool selection ---------------------------------------------------------------------------------------------------
    enable_sql_tool: bool = True

    # Rate limiting ----------------------------------------------------------------------------------------------------
    rate_limit_max_requests: int = 100
    rate_limit_window_minutes: int = 1

    # Logging ----------------------------------------------------------------------------------------------------------
    log_level: str = "INFO"

    @field_validator("s3_endpoint")
    @classmethod
    def strip_scheme(cls, value: str) -> str:
        """Accept `https://minio...` as well as the bare host Onyxia injects."""
        return value.removeprefix("https://").removeprefix("http://").rstrip("/")

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
        populate_by_name=True,
    )


def load_settings() -> Settings:
    return Settings()
