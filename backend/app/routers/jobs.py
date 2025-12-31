"""Jobs API endpoints."""

from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, BackgroundTasks

from app.middleware.auth import CurrentUser
from app.models.schemas import (
    JobCreate,
    JobResponse,
    TTSSettings,
    ErrorResponse,
)
from app.services import firestore
from app.agents.conversion_orchestrator import (
    get_conversion_orchestrator_agent,
    VALID_TRANSITIONS,
)

router = APIRouter()


def _job_to_response(job: dict[str, Any]) -> JobResponse:
    """Convert Firestore job document to JobResponse."""
    error = None
    if job.get("error"):
        error = ErrorResponse(
            code=job["error"].get("code", "unknown"),
            message=job["error"].get("message", "Unknown error"),
            details=job["error"].get("context"),
        )
    
    settings = job.get("settings", {})
    
    return JobResponse(
        id=job["id"],
        book_id=job["bookId"],
        owner_id=job["ownerId"],
        state=job["state"],
        voice_id=job["voiceId"],
        settings=TTSSettings(
            stability=settings.get("stability", 0.5),
            similarity_boost=settings.get("similarityBoost", 0.75),
            style=settings.get("style", 0),
        ),
        error=error,
        created_at=job["createdAt"],
        updated_at=job["updatedAt"],
    )


async def _process_job_background(job_id: str) -> None:
    """Background task to process a job."""
    agent = get_conversion_orchestrator_agent()
    await agent.process(job_id)


async def _retry_job_background(job_id: str) -> None:
    """Background task to retry a failed job."""
    agent = get_conversion_orchestrator_agent()
    await agent.retry_from_checkpoint(job_id)


@router.post("", response_model=JobResponse)
async def create_job(
    request: JobCreate,
    user: CurrentUser,
    background_tasks: BackgroundTasks,
) -> JobResponse:
    """
    Create a new conversion job (requires authentication).
    
    Creates a job record and starts the conversion process in the background.
    The job progresses through states: VALIDATING -> EXTRACTING -> SEGMENTING -> 
    CHUNKING -> TTS -> STITCHING -> READY (or FAILED).
    """
    # Verify book exists and user owns it
    book = await firestore.get_book(request.book_id)
    if book is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "resource/not-found",
                "message": f"Book with ID {request.book_id} not found",
            },
        )
    
    if book.get("ownerId") != user.uid:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "resource/forbidden",
                "message": "You do not have permission to create a job for this book",
            },
        )
    
    # Check if book is in a valid state for conversion
    book_status = book.get("status")
    if book_status == "READY":
        raise HTTPException(
            status_code=400,
            detail={
                "code": "job/book-already-converted",
                "message": "This book has already been converted",
            },
        )
    
    # Create the job
    agent = get_conversion_orchestrator_agent()
    job_id = await agent.create_job(
        book_id=request.book_id,
        owner_id=user.uid,
        voice_id=request.voice_id,
        tts_settings=request.settings,
    )
    
    # Update book status to PROCESSING
    await firestore.update_book(request.book_id, {"status": "PROCESSING"})
    
    # Start processing in background
    background_tasks.add_task(_process_job_background, job_id)
    
    # Get the created job
    job = await agent.get_job(job_id)
    
    return _job_to_response(job)


@router.get("/{job_id}", response_model=JobResponse)
async def get_job(job_id: str, user: CurrentUser) -> JobResponse:
    """
    Get job status (requires authentication).
    
    Returns the current state and details of a conversion job.
    Users can only access their own jobs.
    """
    agent = get_conversion_orchestrator_agent()
    job = await agent.get_job(job_id)
    
    if job is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "resource/not-found",
                "message": f"Job with ID {job_id} not found",
            },
        )
    
    # Verify user owns the job
    if job.get("ownerId") != user.uid:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "resource/forbidden",
                "message": "You do not have permission to access this job",
            },
        )
    
    return _job_to_response(job)


@router.post("/{job_id}/retry", response_model=JobResponse)
async def retry_job(
    job_id: str,
    user: CurrentUser,
    background_tasks: BackgroundTasks,
) -> JobResponse:
    """
    Retry a failed job (requires authentication).
    
    Resumes processing from the last successful checkpoint.
    Only jobs in FAILED state can be retried.
    """
    agent = get_conversion_orchestrator_agent()
    job = await agent.get_job(job_id)
    
    if job is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "resource/not-found",
                "message": f"Job with ID {job_id} not found",
            },
        )
    
    # Verify user owns the job
    if job.get("ownerId") != user.uid:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "resource/forbidden",
                "message": "You do not have permission to retry this job",
            },
        )
    
    # Verify job is in FAILED state
    if job.get("state") != "FAILED":
        raise HTTPException(
            status_code=400,
            detail={
                "code": "job/not-failed",
                "message": f"Job is in state {job.get('state')}, only FAILED jobs can be retried",
            },
        )
    
    # Start retry in background
    background_tasks.add_task(_retry_job_background, job_id)
    
    # Return current job state (will be updated by background task)
    return _job_to_response(job)
