import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from mcpannuaire.services.loader import S3Options, read_parquet
from mcpannuaire.settings import Settings

S3 = S3Options(endpoint="minio.example", region="us-east-1", anonymous=True)


def test_missing_columns_refused(tmp_path):
    path = tmp_path / "bad.parquet"
    pq.write_table(pa.table({"tableau": ["1.1"]}), path)
    with pytest.raises(ValueError, match="lacks the columns"):
        read_parquet(str(path), S3, 5)


def test_onyxia_variables_are_read(monkeypatch):
    monkeypatch.setenv("DATA_URI", "s3://bucket/f.parquet")
    monkeypatch.setenv("AWS_S3_ENDPOINT", "https://minio.lab.sspcloud.fr/")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "key")
    settings = Settings(_env_file=None)
    assert settings.s3_endpoint == "minio.lab.sspcloud.fr"
    assert settings.aws_access_key_id.get_secret_value() == "key"
