"""S3-compatible object storage with SHA-256 logging."""
from __future__ import annotations

import hashlib
from io import BytesIO

import boto3
from botocore.client import Config

from app.core.config import settings


def _client():
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint,
        aws_access_key_id=settings.s3_access_key,
        aws_secret_access_key=settings.s3_secret_key,
        region_name=settings.s3_region,
        config=Config(signature_version="s3v4"),
    )


def ensure_bucket() -> None:
    s3 = _client()
    try:
        s3.head_bucket(Bucket=settings.s3_bucket)
    except Exception:
        s3.create_bucket(Bucket=settings.s3_bucket)


def upload_bytes(key: str, payload: bytes, content_type: str) -> tuple[str, str]:
    """Upload payload, return (object_uri, sha256)."""
    s3 = _client()
    digest = hashlib.sha256(payload).hexdigest()
    s3.put_object(
        Bucket=settings.s3_bucket,
        Key=key,
        Body=BytesIO(payload),
        ContentType=content_type,
        Metadata={"sha256": digest},
    )
    return f"s3://{settings.s3_bucket}/{key}", digest
