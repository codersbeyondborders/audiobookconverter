"""Chapters API endpoints."""

from fastapi import APIRouter, HTTPException, Query

from app.middleware.auth import CurrentUser
from app.models.schemas import SignedUrlResponse, ChapterResponse
from app.services import firestore
from app.services.gcs import generate_download_signed_url
from app.config import settings

router = APIRouter()


def get_audio_blob_path(book_id: str, chapter_id: str) -> str:
    """
    Generate the GCS blob path for chapter audio.
    
    Args:
        book_id: Book's ID
        chapter_id: Chapter's ID
        
    Returns:
        Blob path in format: {bookId}/chapters/{chapterId}.mp3
    """
    return f"{book_id}/chapters/{chapter_id}.mp3"


@router.get("/{chapter_id}/audio-url", response_model=SignedUrlResponse)
async def get_audio_url(
    chapter_id: str,
    book_id: str = Query(..., description="Book ID the chapter belongs to"),
    user: CurrentUser = None,
) -> SignedUrlResponse:
    """
    Get signed URL for chapter audio (requires authentication).
    
    Validates user ownership of the book before generating the URL.
    Returns a signed CDN URL with 60-minute expiration for audio playback.
    
    Requirements: 7.1
    """
    # Get the book to validate ownership
    book = await firestore.get_book(book_id)
    if book is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "resource/not-found",
                "message": f"Book with ID {book_id} not found",
            },
        )
    
    # Validate user ownership
    if book.get("ownerId") != user.uid:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "resource/forbidden",
                "message": "You do not have permission to access this book's audio",
            },
        )
    
    # Get the chapter to validate it exists
    chapter = await firestore.get_chapter(book_id, chapter_id)
    if chapter is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "resource/not-found",
                "message": f"Chapter with ID {chapter_id} not found",
            },
        )
    
    # Check if audio is available
    audio_path = chapter.get("audioPath")
    if not audio_path:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "resource/not-found",
                "message": "Audio not yet available for this chapter",
            },
        )
    
    # Generate signed URL for audio download
    # Use CDN base URL if configured, otherwise use direct GCS signed URL
    blob_path = get_audio_blob_path(book_id, chapter_id)
    url, expires_at = generate_download_signed_url(
        bucket_name=settings.gcs_bucket_audio_final,
        blob_path=blob_path,
        expiration_minutes=60,
    )
    
    # If CDN is configured, replace the GCS URL with CDN URL
    if settings.cdn_base_url:
        # CDN URL format: {cdn_base_url}/{blob_path}
        # The signed URL parameters are still needed for authentication
        url_parts = url.split("?")
        if len(url_parts) == 2:
            cdn_url = f"{settings.cdn_base_url}/{blob_path}?{url_parts[1]}"
            url = cdn_url
    
    return SignedUrlResponse(url=url, expires_at=expires_at)


@router.get("", response_model=list[ChapterResponse])
async def list_chapters(
    book_id: str = Query(..., description="Book ID to list chapters for"),
    user: CurrentUser = None,
) -> list[ChapterResponse]:
    """
    List all chapters for a book (requires authentication).
    
    Validates user ownership of the book before returning chapters.
    Returns chapters sorted by order.
    
    Requirements: 7.2
    """
    # Get the book to validate ownership
    book = await firestore.get_book(book_id)
    if book is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "resource/not-found",
                "message": f"Book with ID {book_id} not found",
            },
        )
    
    # Validate user ownership
    if book.get("ownerId") != user.uid:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "resource/forbidden",
                "message": "You do not have permission to access this book's chapters",
            },
        )
    
    # Get all chapters for the book
    chapters = await firestore.get_chapters(book_id)
    
    return [
        ChapterResponse(
            id=ch["id"],
            book_id=ch["bookId"],
            title=ch["title"],
            start_page=ch["startPage"],
            end_page=ch["endPage"],
            audio_path=ch.get("audioPath"),
            duration=ch.get("duration"),
            order=ch["order"],
        )
        for ch in chapters
    ]
