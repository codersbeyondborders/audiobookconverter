"""Pydantic schemas for API requests and responses."""

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field


# TTS Settings
class TTSSettings(BaseModel):
    """TTS configuration settings."""

    stability: float = Field(ge=0, le=1, default=0.5)
    similarity_boost: float = Field(ge=0, le=1, default=0.75)
    style: float = Field(ge=0, le=1, default=0)


# TTS Preview
class TTSPreviewRequest(BaseModel):
    """Request for TTS preview."""

    text: str = Field(max_length=500)
    voice_id: str
    settings: TTSSettings = TTSSettings()


# Job States
JobState = Literal[
    "VALIDATING",
    "EXTRACTING",
    "SEGMENTING",
    "CHUNKING",
    "TTS",
    "STITCHING",
    "READY",
    "FAILED",
]

BookStatus = Literal["UPLOADING", "PROCESSING", "READY", "FAILED"]
ChunkStatus = Literal["PENDING", "PROCESSING", "COMPLETED", "FAILED"]
PdfClassification = Literal["DIGITAL", "SCANNED", "HYBRID"]
ExtractionSource = Literal["NATIVE", "OCR"]


# Error Response
class ErrorResponse(BaseModel):
    """API error response."""

    code: str
    message: str
    details: dict | None = None


# Signed URL Response
class SignedUrlResponse(BaseModel):
    """Signed URL response."""

    url: str
    expires_at: datetime
    blob_path: str | None = None


# Book
class BookCreate(BaseModel):
    """Request to create a book."""

    title: str
    author: str | None = None


class BookResponse(BaseModel):
    """Book response."""

    id: str
    owner_id: str
    title: str
    author: str | None
    status: BookStatus
    pdf_path: str
    cover_url: str | None
    created_at: datetime
    updated_at: datetime


class BookListResponse(BaseModel):
    """Book list item response (for public listing)."""

    id: str
    title: str
    author: str | None
    status: BookStatus
    cover_url: str | None
    created_at: datetime


class PublicBookDetailResponse(BaseModel):
    """Public book detail response (no auth required)."""

    id: str
    title: str
    author: str | None
    status: BookStatus
    cover_url: str | None
    created_at: datetime
    chapter_count: int = 0


# Job
class JobCreate(BaseModel):
    """Request to create a job."""

    book_id: str
    voice_id: str
    settings: TTSSettings = TTSSettings()


class JobResponse(BaseModel):
    """Job response."""

    id: str
    book_id: str
    owner_id: str
    state: JobState
    voice_id: str
    settings: TTSSettings
    error: ErrorResponse | None = None
    created_at: datetime
    updated_at: datetime


# Chapter
class ChapterResponse(BaseModel):
    """Chapter response."""

    id: str
    book_id: str
    title: str
    start_page: int
    end_page: int
    audio_path: str | None
    duration: float | None
    order: int


# Voice
class VoiceResponse(BaseModel):
    """Voice response."""

    id: str
    owner_id: str
    name: str
    is_demo: bool
    created_at: datetime


class VoiceCloneRequest(BaseModel):
    """Request to clone a voice."""

    name: str = Field(min_length=1, max_length=100)
    sample_paths: list[str] = Field(
        min_length=1,
        max_length=25,
        description="List of GCS paths to voice sample files"
    )
    consent_acknowledged: bool = Field(
        description="User must acknowledge consent for voice cloning"
    )


class VoiceSampleUploadRequest(BaseModel):
    """Request for voice sample upload URL."""

    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(
        default="audio/mpeg",
        description="MIME type of the audio file (audio/mpeg, audio/wav, audio/ogg)"
    )


# PDF Validation
class PdfValidationResult(BaseModel):
    """PDF validation result."""

    type: PdfClassification
    requires_ocr: bool
    page_count: int
    warnings: list[str]
    errors: list[str]


# Page Model
class PageModel(BaseModel):
    """Extracted page model."""

    page: int
    text: str
    source: ExtractionSource
    confidence: float = Field(ge=0, le=1)


# Chapter Segmentation
SegmentationMethod = Literal["TOC", "HEADINGS", "GEMINI", "SINGLE"]


class ChapterBoundary(BaseModel):
    """Detected chapter boundary."""

    title: str
    start_page: int
    end_page: int
    order: int


class SegmentationResultResponse(BaseModel):
    """Chapter segmentation result response."""

    chapters: list[ChapterBoundary]
    toc_found: bool
    method: SegmentationMethod


# Chunk Planning
class ChunkModel(BaseModel):
    """A text chunk ready for TTS processing."""

    id: str
    chapter_id: str
    text: str
    text_hash: str
    order: int


class ChunkPlanResultResponse(BaseModel):
    """Chunk planning result response."""

    chunks: list[ChunkModel]
    total_characters: int
    chapter_id: str
