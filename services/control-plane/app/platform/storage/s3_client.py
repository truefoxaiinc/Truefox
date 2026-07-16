from typing import Protocol, cast
from urllib.parse import urlparse

import boto3
from botocore.config import Config


class S3Client(Protocol):
    def head_bucket(self, *, Bucket: str) -> object: ...

    def close(self) -> None: ...


class ObjectStorage:
    def __init__(
        self, endpoint: str, access_key: str, secret_key: str, bucket: str, region: str
    ) -> None:
        parsed = urlparse(endpoint)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("S3 endpoint must be an absolute HTTP(S) URL")
        if not access_key or not secret_key or not bucket:
            raise ValueError("S3 credentials and bucket must be configured")
        self.bucket = bucket
        self.client = cast(
            S3Client,
            boto3.client(
                "s3",
                endpoint_url=endpoint,
                aws_access_key_id=access_key,
                aws_secret_access_key=secret_key,
                region_name=region,
                config=Config(
                    connect_timeout=3,
                    read_timeout=3,
                    retries={"max_attempts": 1, "mode": "standard"},
                ),
            ),
        )

    def bucket_exists(self) -> bool:
        try:
            self.client.head_bucket(Bucket=self.bucket)
            return True
        except Exception:
            return False

    def close(self) -> None:
        self.client.close()
