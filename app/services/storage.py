import os, uuid
from pathlib import Path
from app.core.config import settings

UPLOAD_DIR = Path("uploads")

def save_upload(filename: str, content: bytes, content_type: str | None) -> str:
    """Save to S3 when configured, otherwise to local uploads/. Returns a private storage key."""
    key = f"documents/{uuid.uuid4().hex}-{Path(filename).name}"
    if settings.aws_s3_bucket:
        import boto3
        client = boto3.client("s3", region_name=settings.aws_region,
                              aws_access_key_id=settings.aws_access_key_id or None,
                              aws_secret_access_key=settings.aws_secret_access_key or None)
        client.put_object(Bucket=settings.aws_s3_bucket, Key=key, Body=content, ContentType=content_type or "application/octet-stream")
        return key
    path = UPLOAD_DIR / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return key

def presigned_url(key: str, expires: int = 900) -> str | None:
    if not settings.aws_s3_bucket:
        return None
    import boto3
    client = boto3.client("s3", region_name=settings.aws_region,
                          aws_access_key_id=settings.aws_access_key_id or None,
                          aws_secret_access_key=settings.aws_secret_access_key or None)
    return client.generate_presigned_url("get_object", Params={"Bucket": settings.aws_s3_bucket, "Key": key}, ExpiresIn=expires)

def read_local(key: str) -> bytes | None:
    path = UPLOAD_DIR / key
    return path.read_bytes() if path.exists() else None
