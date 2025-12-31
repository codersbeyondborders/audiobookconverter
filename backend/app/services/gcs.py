"""Google Cloud Storage service for file operations."""

from datetime import datetime, timedelta, timezone
from google.cloud import storage

from app.config import settings


# GCS client singleton
_client: storage.Client | None = None


def get_gcs_client() -> storage.Client:
    """Get or initialize GCS client."""
    global _client
    if _client is None:
        # Use service account credentials for signing URLs
        if settings.firebase_credentials_path:
            _client = storage.Client.from_service_account_json(
                settings.firebase_credentials_path,
                project=settings.gcp_project_id,
            )
        else:
            _client = storage.Client(project=settings.gcp_project_id)
    return _client


def generate_upload_signed_url(
    bucket_name: str,
    blob_path: str,
    content_type: str = "application/pdf",
    expiration_minutes: int = 15,
) -> tuple[str, datetime]:
    """
    Generate a signed URL for uploading a file to GCS.
    
    Args:
        bucket_name: Name of the GCS bucket
        blob_path: Path within the bucket for the file
        content_type: MIME type of the file to upload
        expiration_minutes: URL expiration time in minutes
        
    Returns:
        Tuple of (signed_url, expiration_datetime)
    """
    client = get_gcs_client()
    bucket = client.bucket(bucket_name)
    blob = bucket.blob(blob_path)
    
    expiration = timedelta(minutes=expiration_minutes)
    expires_at = datetime.now(timezone.utc) + expiration
    
    url = blob.generate_signed_url(
        version="v4",
        expiration=expiration,
        method="PUT",
        content_type=content_type,
    )
    
    return url, expires_at


def generate_download_signed_url(
    bucket_name: str,
    blob_path: str,
    expiration_minutes: int = 60,
) -> tuple[str, datetime]:
    """
    Generate a signed URL for downloading a file from GCS.
    
    Args:
        bucket_name: Name of the GCS bucket
        blob_path: Path within the bucket for the file
        expiration_minutes: URL expiration time in minutes
        
    Returns:
        Tuple of (signed_url, expiration_datetime)
    """
    client = get_gcs_client()
    bucket = client.bucket(bucket_name)
    blob = bucket.blob(blob_path)
    
    expiration = timedelta(minutes=expiration_minutes)
    expires_at = datetime.now(timezone.utc) + expiration
    
    url = blob.generate_signed_url(
        version="v4",
        expiration=expiration,
        method="GET",
    )
    
    return url, expires_at


def get_blob_path_for_pdf(user_id: str, book_id: str) -> str:
    """
    Generate the GCS blob path for a PDF file.
    
    Args:
        user_id: User's UID
        book_id: Book's ID
        
    Returns:
        Blob path in format: {uid}/{bookId}/original.pdf
    """
    return f"{user_id}/{book_id}/original.pdf"


def check_blob_exists(bucket_name: str, blob_path: str) -> bool:
    """
    Check if a blob exists in GCS.
    
    Args:
        bucket_name: Name of the GCS bucket
        blob_path: Path within the bucket
        
    Returns:
        True if blob exists, False otherwise
    """
    client = get_gcs_client()
    bucket = client.bucket(bucket_name)
    blob = bucket.blob(blob_path)
    return blob.exists()


def get_blob_path_for_voice_sample(user_id: str, filename: str) -> str:
    """
    Generate the GCS blob path for a voice sample file.
    
    Args:
        user_id: User's UID
        filename: Original filename of the sample
        
    Returns:
        Blob path in format: {uid}/samples/{filename}
    """
    import uuid
    # Add UUID to prevent filename collisions
    unique_filename = f"{uuid.uuid4()}_{filename}"
    return f"{user_id}/samples/{unique_filename}"


def delete_blob(bucket_name: str, blob_path: str) -> bool:
    """
    Delete a blob from GCS.
    
    Args:
        bucket_name: Name of the GCS bucket
        blob_path: Path within the bucket
        
    Returns:
        True if blob was deleted, False if it didn't exist
    """
    client = get_gcs_client()
    bucket = client.bucket(bucket_name)
    blob = bucket.blob(blob_path)
    if blob.exists():
        blob.delete()
        return True
    return False


def delete_blobs(bucket_name: str, blob_paths: list[str]) -> int:
    """
    Delete multiple blobs from GCS.
    
    Args:
        bucket_name: Name of the GCS bucket
        blob_paths: List of paths within the bucket
        
    Returns:
        Number of blobs deleted
    """
    deleted_count = 0
    for path in blob_paths:
        if delete_blob(bucket_name, path):
            deleted_count += 1
    return deleted_count
