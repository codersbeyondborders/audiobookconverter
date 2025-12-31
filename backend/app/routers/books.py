"""Books API endpoints."""

import uuid
from fastapi import APIRouter, HTTPException, Query
from typing import Optional

from app.middleware.auth import CurrentUser, OptionalUser
from app.models.schemas import (
    BookCreate,
    BookResponse,
    BookListResponse,
    PublicBookDetailResponse,
    PdfValidationResult,
    SignedUrlResponse,
)
from app.services import firestore
from app.services.gcs import (
    generate_upload_signed_url,
    get_blob_path_for_pdf,
)
from app.agents.pdf_validation import get_pdf_validation_agent
from app.config import settings

router = APIRouter()


@router.get("", response_model=list[BookListResponse])
async def list_books(
    status: Optional[str] = Query(None, description="Filter by book status"),
    limit: int = Query(50, ge=1, le=100, description="Maximum number of books to return"),
) -> list[BookListResponse]:
    """List public books (no auth required)."""
    books = await firestore.get_public_books(status=status, limit=limit)
    return [
        BookListResponse(
            id=book["id"],
            title=book["title"],
            author=book.get("author"),
            status=book["status"],
            cover_url=book.get("coverUrl"),
            created_at=book["createdAt"],
        )
        for book in books
    ]


@router.get("/public/{book_id}", response_model=PublicBookDetailResponse)
async def get_public_book(book_id: str) -> PublicBookDetailResponse:
    """
    Get public book details (no auth required).
    
    Returns book information including chapter count for public viewing.
    """
    book = await firestore.get_book(book_id)
    if book is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "resource/not-found",
                "message": f"Book with ID {book_id} not found",
            },
        )
    
    # Get chapter count
    chapters = await firestore.get_chapters(book_id)
    chapter_count = len(chapters)
    
    return PublicBookDetailResponse(
        id=book["id"],
        title=book["title"],
        author=book.get("author"),
        status=book["status"],
        cover_url=book.get("coverUrl"),
        created_at=book["createdAt"],
        chapter_count=chapter_count,
    )


@router.get("/user", response_model=list[BookResponse])
async def get_user_books(user: CurrentUser) -> list[BookResponse]:
    """Get all books owned by the authenticated user."""
    books = await firestore.get_user_books(user.uid)
    return [
        BookResponse(
            id=book["id"],
            owner_id=book["ownerId"],
            title=book["title"],
            author=book.get("author"),
            status=book["status"],
            pdf_path=book["pdfPath"],
            cover_url=book.get("coverUrl"),
            created_at=book["createdAt"],
            updated_at=book["updatedAt"],
        )
        for book in books
    ]


@router.get("/{book_id}")
async def get_book(book_id: str, user: CurrentUser) -> BookResponse:
    """Get book details (requires authentication for user's books)."""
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
                "message": "You do not have permission to access this book",
            },
        )
    
    return BookResponse(
        id=book["id"],
        owner_id=book["ownerId"],
        title=book["title"],
        author=book.get("author"),
        status=book["status"],
        pdf_path=book["pdfPath"],
        cover_url=book.get("coverUrl"),
        created_at=book["createdAt"],
        updated_at=book["updatedAt"],
    )


@router.post("", response_model=BookResponse)
async def create_book(request: BookCreate, user: CurrentUser) -> BookResponse:
    """Create a new book record (requires authentication)."""
    book_id = str(uuid.uuid4())
    pdf_path = get_blob_path_for_pdf(user.uid, book_id)
    
    book_data = await firestore.create_book(
        book_id=book_id,
        owner_id=user.uid,
        title=request.title,
        author=request.author,
        pdf_path=pdf_path,
    )
    
    return BookResponse(
        id=book_data["id"],
        owner_id=book_data["ownerId"],
        title=book_data["title"],
        author=book_data["author"],
        status=book_data["status"],
        pdf_path=book_data["pdfPath"],
        cover_url=book_data["coverUrl"],
        created_at=book_data["createdAt"],
        updated_at=book_data["updatedAt"],
    )


@router.post("/{book_id}/upload-url", response_model=SignedUrlResponse)
async def get_upload_url(book_id: str, user: CurrentUser) -> SignedUrlResponse:
    """
    Get signed URL for PDF upload (requires authentication).
    
    Validates user ownership of the book before generating the URL.
    Returns a signed URL with 15-minute expiration for uploading PDF files.
    """
    # Check if book exists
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
                "message": "You do not have permission to upload to this book",
            },
        )
    
    # Generate signed URL for PDF upload
    blob_path = get_blob_path_for_pdf(user.uid, book_id)
    url, expires_at = generate_upload_signed_url(
        bucket_name=settings.gcs_bucket_pdf_input,
        blob_path=blob_path,
        content_type="application/pdf",
        expiration_minutes=15,
    )
    
    return SignedUrlResponse(url=url, expires_at=expires_at)



@router.post("/{book_id}/validate", response_model=PdfValidationResult)
async def validate_pdf(book_id: str, user: CurrentUser) -> PdfValidationResult:
    """
    Validate an uploaded PDF file (requires authentication).
    
    Validates user ownership and then runs PDF validation checks:
    - MIME type validation
    - PDF structure validation
    - Encryption detection
    - Embedded JavaScript detection
    - Classification as DIGITAL, SCANNED, or HYBRID
    """
    # Check if book exists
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
                "message": "You do not have permission to validate this book",
            },
        )
    
    # Get the PDF path and validate
    pdf_path = book.get("pdfPath")
    if not pdf_path:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "validation/no-pdf",
                "message": "No PDF file associated with this book",
            },
        )
    
    # Run validation
    agent = get_pdf_validation_agent()
    result = await agent.validate(pdf_path)
    
    # Update book status based on validation result
    if result.errors:
        await firestore.update_book(book_id, {"status": "FAILED"})
    else:
        await firestore.update_book(
            book_id,
            {
                "status": "PROCESSING",
                "pdfClassification": result.type,
                "requiresOcr": result.requires_ocr,
                "pageCount": result.page_count,
            },
        )
    
    return result
