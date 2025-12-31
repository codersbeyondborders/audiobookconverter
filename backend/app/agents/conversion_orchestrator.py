"""Conversion Orchestrator Agent for managing the PDF to audiobook conversion workflow."""

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

from google.cloud import firestore

from app.config import settings
from app.models.schemas import (
    JobState,
    TTSSettings,
    PageModel,
)
from app.agents.pdf_validation import get_pdf_validation_agent
from app.agents.extraction_router import get_extraction_router_agent
from app.agents.chapter_segmentation import get_chapter_segmentation_agent
from app.agents.chunk_planning import get_chunk_planning_agent
from app.workers.tts import get_tts_worker
from app.workers.stitch import get_stitch_worker


logger = logging.getLogger(__name__)


# Valid state transitions
VALID_TRANSITIONS: dict[JobState, list[JobState]] = {
    "VALIDATING": ["EXTRACTING", "FAILED"],
    "EXTRACTING": ["SEGMENTING", "FAILED"],
    "SEGMENTING": ["CHUNKING", "FAILED"],
    "CHUNKING": ["TTS", "FAILED"],
    "TTS": ["STITCHING", "FAILED"],
    "STITCHING": ["READY", "FAILED"],
    "READY": [],  # Terminal state
    "FAILED": [],  # Terminal state (can be retried via new job or retry endpoint)
}

# States that can be resumed from
RESUMABLE_STATES: set[JobState] = {
    "VALIDATING",
    "EXTRACTING",
    "SEGMENTING",
    "CHUNKING",
    "TTS",
    "STITCHING",
}


@dataclass
class Checkpoint:
    """Checkpoint data for job recovery."""
    
    state: JobState
    completed_chunks: list[str]
    last_successful_page: Optional[int]
    timestamp: datetime
    
    def to_dict(self) -> dict[str, Any]:
        """Convert to Firestore-compatible dict."""
        return {
            "state": self.state,
            "completedChunks": self.completed_chunks,
            "lastSuccessfulPage": self.last_successful_page,
            "timestamp": self.timestamp,
        }
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Checkpoint":
        """Create from Firestore dict."""
        return cls(
            state=data["state"],
            completed_chunks=data.get("completedChunks", []),
            last_successful_page=data.get("lastSuccessfulPage"),
            timestamp=data.get("timestamp", datetime.now(timezone.utc)),
        )


@dataclass
class ErrorDetails:
    """Error details for failed jobs."""
    
    code: str
    message: str
    context: dict[str, Any]
    timestamp: datetime
    
    def to_dict(self) -> dict[str, Any]:
        """Convert to Firestore-compatible dict."""
        return {
            "code": self.code,
            "message": self.message,
            "context": self.context,
            "timestamp": self.timestamp,
        }


@dataclass
class JobResult:
    """Result from job processing."""
    
    job_id: str
    final_state: JobState
    success: bool
    error: Optional[ErrorDetails] = None
    chapters_created: int = 0
    audio_files_created: int = 0


class ConversionOrchestratorAgent:
    """
    Root agent managing the conversion state machine.
    
    Invokes sub-agents based on current job state.
    Writes checkpoints after each successful step.
    Handles state transitions according to defined rules.
    
    States:
    - VALIDATING: PDF validation and classification
    - EXTRACTING: Text extraction (native + OCR)
    - SEGMENTING: Chapter detection using Gemini
    - CHUNKING: Text splitting for TTS
    - TTS: Audio generation for each chunk
    - STITCHING: Combining chunks into chapter files
    - READY: Conversion complete
    - FAILED: Conversion failed (with error details)
    """
    
    def __init__(self):
        self._firestore_client: Optional[firestore.Client] = None
    
    @property
    def firestore_client(self) -> firestore.Client:
        """Get or initialize Firestore client."""
        if self._firestore_client is None:
            self._firestore_client = firestore.Client(
                project=settings.firebase_project_id
            )
        return self._firestore_client
    
    async def create_job(
        self,
        book_id: str,
        owner_id: str,
        voice_id: str,
        tts_settings: Optional[TTSSettings] = None,
    ) -> str:
        """
        Create a new conversion job.
        
        Args:
            book_id: ID of the book to convert
            owner_id: User ID who owns the job
            voice_id: ElevenLabs voice ID to use
            tts_settings: TTS configuration settings
            
        Returns:
            Job ID
        """
        job_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        
        if tts_settings is None:
            tts_settings = TTSSettings()
        
        job_data = {
            "id": job_id,
            "bookId": book_id,
            "ownerId": owner_id,
            "state": "VALIDATING",
            "voiceId": voice_id,
            "settings": {
                "stability": tts_settings.stability,
                "similarityBoost": tts_settings.similarity_boost,
                "style": tts_settings.style,
            },
            "checkpoint": None,
            "error": None,
            "createdAt": now,
            "updatedAt": now,
        }
        
        self.firestore_client.collection("jobs").document(job_id).set(job_data)
        logger.info(f"Created job {job_id} for book {book_id}")
        
        return job_id

    async def get_job(self, job_id: str) -> Optional[dict[str, Any]]:
        """
        Get job data from Firestore.
        
        Args:
            job_id: Job ID
            
        Returns:
            Job data dict or None if not found
        """
        doc = self.firestore_client.collection("jobs").document(job_id).get()
        if doc.exists:
            return doc.to_dict()
        return None
    
    async def process(self, job_id: str) -> JobResult:
        """
        Execute the state machine until completion or failure.
        
        Args:
            job_id: Job ID to process
            
        Returns:
            JobResult with final state and outcome
        """
        job = await self.get_job(job_id)
        if job is None:
            return JobResult(
                job_id=job_id,
                final_state="FAILED",
                success=False,
                error=ErrorDetails(
                    code="job/not-found",
                    message=f"Job {job_id} not found",
                    context={},
                    timestamp=datetime.now(timezone.utc),
                ),
            )
        
        current_state: JobState = job["state"]
        book_id = job["bookId"]
        voice_id = job["voiceId"]
        tts_settings = TTSSettings(
            stability=job["settings"]["stability"],
            similarity_boost=job["settings"]["similarityBoost"],
            style=job["settings"]["style"],
        )
        
        # Get book data
        book = await self._get_book(book_id)
        if book is None:
            error = ErrorDetails(
                code="book/not-found",
                message=f"Book {book_id} not found",
                context={"bookId": book_id},
                timestamp=datetime.now(timezone.utc),
            )
            await self._transition_to_failed(job_id, error)
            return JobResult(
                job_id=job_id,
                final_state="FAILED",
                success=False,
                error=error,
            )
        
        chapters_created = 0
        audio_files_created = 0
        
        # Process through state machine
        while current_state not in ("READY", "FAILED"):
            try:
                next_state = await self._process_state(
                    job_id=job_id,
                    current_state=current_state,
                    book=book,
                    voice_id=voice_id,
                    tts_settings=tts_settings,
                )
                
                if next_state == "FAILED":
                    break
                
                # Write checkpoint after successful state completion
                await self._write_checkpoint(job_id, next_state)
                
                # Transition to next state
                await self._transition_state(job_id, current_state, next_state)
                current_state = next_state
                
            except Exception as e:
                logger.exception(f"Error processing job {job_id} in state {current_state}")
                error = ErrorDetails(
                    code=f"processing/{current_state.lower()}-failed",
                    message=str(e),
                    context={"state": current_state},
                    timestamp=datetime.now(timezone.utc),
                )
                await self._transition_to_failed(job_id, error)
                return JobResult(
                    job_id=job_id,
                    final_state="FAILED",
                    success=False,
                    error=error,
                )
        
        # Get final job state
        final_job = await self.get_job(job_id)
        final_state = final_job["state"] if final_job else "FAILED"
        
        return JobResult(
            job_id=job_id,
            final_state=final_state,
            success=final_state == "READY",
            chapters_created=chapters_created,
            audio_files_created=audio_files_created,
        )
    
    async def retry_from_checkpoint(self, job_id: str) -> JobResult:
        """
        Retry a failed job from its last checkpoint.
        
        Args:
            job_id: Job ID to retry
            
        Returns:
            JobResult with final state and outcome
        """
        job = await self.get_job(job_id)
        if job is None:
            return JobResult(
                job_id=job_id,
                final_state="FAILED",
                success=False,
                error=ErrorDetails(
                    code="job/not-found",
                    message=f"Job {job_id} not found",
                    context={},
                    timestamp=datetime.now(timezone.utc),
                ),
            )
        
        current_state: JobState = job["state"]
        
        # Can only retry failed jobs
        if current_state != "FAILED":
            return JobResult(
                job_id=job_id,
                final_state=current_state,
                success=False,
                error=ErrorDetails(
                    code="job/not-failed",
                    message=f"Job is in state {current_state}, not FAILED",
                    context={"currentState": current_state},
                    timestamp=datetime.now(timezone.utc),
                ),
            )
        
        # Get checkpoint to resume from
        checkpoint_data = job.get("checkpoint")
        if checkpoint_data:
            checkpoint = Checkpoint.from_dict(checkpoint_data)
            resume_state = checkpoint.state
        else:
            # No checkpoint, start from beginning
            resume_state = "VALIDATING"
        
        # Reset job state to resume point
        await self._update_job(job_id, {
            "state": resume_state,
            "error": None,
        })
        
        logger.info(f"Retrying job {job_id} from state {resume_state}")
        
        # Process from resume point
        return await self.process(job_id)

    async def _process_state(
        self,
        job_id: str,
        current_state: JobState,
        book: dict[str, Any],
        voice_id: str,
        tts_settings: TTSSettings,
    ) -> JobState:
        """
        Process the current state and return the next state.
        
        Args:
            job_id: Job ID
            current_state: Current job state
            book: Book data
            voice_id: Voice ID for TTS
            tts_settings: TTS settings
            
        Returns:
            Next state to transition to
        """
        book_id = book["id"]
        pdf_path = book.get("pdfPath", "")
        
        if current_state == "VALIDATING":
            return await self._process_validating(job_id, book_id, pdf_path)
        
        elif current_state == "EXTRACTING":
            return await self._process_extracting(job_id, book_id, pdf_path, book)
        
        elif current_state == "SEGMENTING":
            return await self._process_segmenting(job_id, book_id)
        
        elif current_state == "CHUNKING":
            return await self._process_chunking(job_id, book_id)
        
        elif current_state == "TTS":
            return await self._process_tts(job_id, book_id, voice_id, tts_settings)
        
        elif current_state == "STITCHING":
            return await self._process_stitching(job_id, book_id)
        
        else:
            logger.error(f"Unknown state: {current_state}")
            return "FAILED"
    
    async def _process_validating(
        self,
        job_id: str,
        book_id: str,
        pdf_path: str,
    ) -> JobState:
        """Process VALIDATING state: validate PDF file."""
        logger.info(f"Job {job_id}: Validating PDF")
        
        agent = get_pdf_validation_agent()
        result = await agent.validate(pdf_path)
        
        if result.errors:
            error = ErrorDetails(
                code="validation/pdf-invalid",
                message="; ".join(result.errors),
                context={"errors": result.errors, "warnings": result.warnings},
                timestamp=datetime.now(timezone.utc),
            )
            await self._transition_to_failed(job_id, error)
            return "FAILED"
        
        # Store validation result in book
        await self._update_book(book_id, {
            "pdfClassification": result.type,
            "requiresOcr": result.requires_ocr,
            "pageCount": result.page_count,
        })
        
        # Store validation result in job for later use
        await self._update_job(job_id, {
            "validationResult": {
                "type": result.type,
                "requiresOcr": result.requires_ocr,
                "pageCount": result.page_count,
                "warnings": result.warnings,
            }
        })
        
        logger.info(f"Job {job_id}: PDF validated as {result.type}")
        return "EXTRACTING"
    
    async def _process_extracting(
        self,
        job_id: str,
        book_id: str,
        pdf_path: str,
        book: dict[str, Any],
    ) -> JobState:
        """Process EXTRACTING state: extract text from PDF."""
        logger.info(f"Job {job_id}: Extracting text")
        
        # Get classification from book or job
        classification = book.get("pdfClassification", "DIGITAL")
        
        agent = get_extraction_router_agent()
        pages = await agent.extract(pdf_path, classification)
        
        if not pages:
            error = ErrorDetails(
                code="extraction/no-text",
                message="No text could be extracted from the PDF",
                context={"pdfPath": pdf_path},
                timestamp=datetime.now(timezone.utc),
            )
            await self._transition_to_failed(job_id, error)
            return "FAILED"
        
        # Store extracted pages in GCS (as JSON)
        await self._store_extracted_pages(book_id, pages)
        
        # Update job with extraction info
        await self._update_job(job_id, {
            "extractionResult": {
                "pageCount": len(pages),
                "ocrPagesCount": sum(1 for p in pages if p.source == "OCR"),
            }
        })
        
        logger.info(f"Job {job_id}: Extracted {len(pages)} pages")
        return "SEGMENTING"
    
    async def _process_segmenting(
        self,
        job_id: str,
        book_id: str,
    ) -> JobState:
        """Process SEGMENTING state: detect chapter boundaries."""
        logger.info(f"Job {job_id}: Segmenting chapters")
        
        # Load extracted pages
        pages = await self._load_extracted_pages(book_id)
        if not pages:
            error = ErrorDetails(
                code="segmentation/no-pages",
                message="No extracted pages found",
                context={"bookId": book_id},
                timestamp=datetime.now(timezone.utc),
            )
            await self._transition_to_failed(job_id, error)
            return "FAILED"
        
        agent = get_chapter_segmentation_agent()
        result = await agent.segment(pages, book_id)
        
        # Update job with segmentation info
        await self._update_job(job_id, {
            "segmentationResult": {
                "chapterCount": len(result.chapters),
                "method": result.method,
                "tocFound": result.toc_found,
            }
        })
        
        logger.info(f"Job {job_id}: Found {len(result.chapters)} chapters using {result.method}")
        return "CHUNKING"
    
    async def _process_chunking(
        self,
        job_id: str,
        book_id: str,
    ) -> JobState:
        """Process CHUNKING state: split text into TTS-ready chunks."""
        logger.info(f"Job {job_id}: Creating chunks")
        
        # Load extracted pages
        pages = await self._load_extracted_pages(book_id)
        if not pages:
            error = ErrorDetails(
                code="chunking/no-pages",
                message="No extracted pages found",
                context={"bookId": book_id},
                timestamp=datetime.now(timezone.utc),
            )
            await self._transition_to_failed(job_id, error)
            return "FAILED"
        
        # Get chapters
        chapters = await self._get_chapters(book_id)
        if not chapters:
            error = ErrorDetails(
                code="chunking/no-chapters",
                message="No chapters found",
                context={"bookId": book_id},
                timestamp=datetime.now(timezone.utc),
            )
            await self._transition_to_failed(job_id, error)
            return "FAILED"
        
        agent = get_chunk_planning_agent()
        total_chunks = 0
        
        for chapter in chapters:
            chapter_id = chapter["id"]
            start_page = chapter["startPage"]
            end_page = chapter["endPage"]
            
            result = agent.plan_from_pages(
                pages=pages,
                chapter_id=chapter_id,
                job_id=job_id,
                start_page=start_page,
                end_page=end_page,
            )
            
            # Store chunks in Firestore
            await self._store_chunks(job_id, chapter_id, result.chunks)
            total_chunks += len(result.chunks)
        
        # Update job with chunking info
        await self._update_job(job_id, {
            "chunkingResult": {
                "totalChunks": total_chunks,
                "chapterCount": len(chapters),
            }
        })
        
        logger.info(f"Job {job_id}: Created {total_chunks} chunks for {len(chapters)} chapters")
        return "TTS"

    async def _process_tts(
        self,
        job_id: str,
        book_id: str,
        voice_id: str,
        tts_settings: TTSSettings,
    ) -> JobState:
        """Process TTS state: generate audio for each chunk."""
        logger.info(f"Job {job_id}: Generating TTS audio")
        
        # Get all chunks for this job
        chunks = await self._get_all_chunks(job_id)
        if not chunks:
            error = ErrorDetails(
                code="tts/no-chunks",
                message="No chunks found for TTS processing",
                context={"jobId": job_id},
                timestamp=datetime.now(timezone.utc),
            )
            await self._transition_to_failed(job_id, error)
            return "FAILED"
        
        # Get checkpoint to skip already completed chunks
        job = await self.get_job(job_id)
        checkpoint_data = job.get("checkpoint") if job else None
        completed_chunks: set[str] = set()
        if checkpoint_data:
            completed_chunks = set(checkpoint_data.get("completedChunks", []))
        
        # Filter to pending chunks
        pending_chunks = [c for c in chunks if c["id"] not in completed_chunks]
        
        worker = get_tts_worker()
        failed_chunks: list[str] = []
        
        for chunk in pending_chunks:
            chunk_id = chunk["id"]
            text = chunk["text"]
            
            result = await worker.generate(
                chunk_id=chunk_id,
                text=text,
                voice_id=voice_id,
                job_id=job_id,
                tts_settings=tts_settings,
            )
            
            if result.success:
                # Update chunk with audio path
                await self._update_chunk(job_id, chunk_id, {
                    "status": "COMPLETED",
                    "audioPath": result.gcs_path,
                    "duration": result.duration_seconds,
                })
                completed_chunks.add(chunk_id)
                
                # Update checkpoint periodically
                if len(completed_chunks) % 10 == 0:
                    await self._write_checkpoint(
                        job_id,
                        "TTS",
                        list(completed_chunks),
                    )
            else:
                failed_chunks.append(chunk_id)
                await self._update_chunk(job_id, chunk_id, {
                    "status": "FAILED",
                    "errorMessage": result.error_message,
                })
        
        if failed_chunks:
            error = ErrorDetails(
                code="tts/chunks-failed",
                message=f"{len(failed_chunks)} chunks failed TTS processing",
                context={"failedChunks": failed_chunks[:10]},  # Limit context size
                timestamp=datetime.now(timezone.utc),
            )
            await self._transition_to_failed(job_id, error)
            return "FAILED"
        
        # Update job with TTS info
        await self._update_job(job_id, {
            "ttsResult": {
                "chunksProcessed": len(chunks),
                "totalDuration": sum(
                    c.get("duration", 0) for c in await self._get_all_chunks(job_id)
                ),
            }
        })
        
        logger.info(f"Job {job_id}: Generated audio for {len(chunks)} chunks")
        return "STITCHING"
    
    async def _process_stitching(
        self,
        job_id: str,
        book_id: str,
    ) -> JobState:
        """Process STITCHING state: combine chunks into chapter files."""
        logger.info(f"Job {job_id}: Stitching audio")
        
        # Get chapters
        chapters = await self._get_chapters(book_id)
        if not chapters:
            error = ErrorDetails(
                code="stitching/no-chapters",
                message="No chapters found",
                context={"bookId": book_id},
                timestamp=datetime.now(timezone.utc),
            )
            await self._transition_to_failed(job_id, error)
            return "FAILED"
        
        worker = get_stitch_worker()
        failed_chapters: list[str] = []
        
        for chapter in chapters:
            chapter_id = chapter["id"]
            
            # Get chunks for this chapter
            chunks = await self._get_chapter_chunks(job_id, chapter_id)
            if not chunks:
                logger.warning(f"No chunks found for chapter {chapter_id}")
                continue
            
            # Sort chunks by order
            chunks.sort(key=lambda c: c.get("order", 0))
            
            # Get audio paths
            chunk_paths = [c["audioPath"] for c in chunks if c.get("audioPath")]
            
            if not chunk_paths:
                logger.warning(f"No audio paths for chapter {chapter_id}")
                continue
            
            result = await worker.stitch_chapter(
                chunk_paths=chunk_paths,
                book_id=book_id,
                chapter_id=chapter_id,
                job_id=job_id,
                delete_chunks=True,
            )
            
            if result.success:
                # Update chapter with audio path
                await self._update_chapter(book_id, chapter_id, {
                    "audioPath": result.gcs_path,
                    "duration": result.duration_seconds,
                })
            else:
                failed_chapters.append(chapter_id)
        
        if failed_chapters:
            error = ErrorDetails(
                code="stitching/chapters-failed",
                message=f"{len(failed_chapters)} chapters failed stitching",
                context={"failedChapters": failed_chapters},
                timestamp=datetime.now(timezone.utc),
            )
            await self._transition_to_failed(job_id, error)
            return "FAILED"
        
        # Update book status to READY
        await self._update_book(book_id, {"status": "READY"})
        
        logger.info(f"Job {job_id}: Stitched {len(chapters)} chapters")
        return "READY"

    # Helper methods for state transitions and data access
    
    async def _transition_state(
        self,
        job_id: str,
        from_state: JobState,
        to_state: JobState,
    ) -> None:
        """
        Transition job to a new state.
        
        Validates the transition is allowed.
        """
        if to_state not in VALID_TRANSITIONS.get(from_state, []):
            raise ValueError(
                f"Invalid state transition: {from_state} -> {to_state}"
            )
        
        await self._update_job(job_id, {"state": to_state})
        logger.info(f"Job {job_id}: {from_state} -> {to_state}")
    
    async def _transition_to_failed(
        self,
        job_id: str,
        error: ErrorDetails,
    ) -> None:
        """Transition job to FAILED state with error details."""
        await self._update_job(job_id, {
            "state": "FAILED",
            "error": error.to_dict(),
        })
        
        # Also update book status
        job = await self.get_job(job_id)
        if job:
            await self._update_book(job["bookId"], {"status": "FAILED"})
        
        logger.error(f"Job {job_id} failed: {error.code} - {error.message}")
    
    async def _write_checkpoint(
        self,
        job_id: str,
        state: JobState,
        completed_chunks: Optional[list[str]] = None,
        last_successful_page: Optional[int] = None,
    ) -> None:
        """Write a checkpoint for job recovery."""
        checkpoint = Checkpoint(
            state=state,
            completed_chunks=completed_chunks or [],
            last_successful_page=last_successful_page,
            timestamp=datetime.now(timezone.utc),
        )
        
        await self._update_job(job_id, {"checkpoint": checkpoint.to_dict()})
        logger.debug(f"Job {job_id}: Checkpoint written at state {state}")
    
    async def _update_job(self, job_id: str, data: dict[str, Any]) -> None:
        """Update job document in Firestore."""
        data["updatedAt"] = datetime.now(timezone.utc)
        self.firestore_client.collection("jobs").document(job_id).update(data)
    
    async def _get_book(self, book_id: str) -> Optional[dict[str, Any]]:
        """Get book document from Firestore."""
        doc = self.firestore_client.collection("books").document(book_id).get()
        if doc.exists:
            return doc.to_dict()
        return None
    
    async def _update_book(self, book_id: str, data: dict[str, Any]) -> None:
        """Update book document in Firestore."""
        data["updatedAt"] = datetime.now(timezone.utc)
        self.firestore_client.collection("books").document(book_id).update(data)
    
    async def _get_chapters(self, book_id: str) -> list[dict[str, Any]]:
        """Get all chapters for a book."""
        docs = (
            self.firestore_client
            .collection("books")
            .document(book_id)
            .collection("chapters")
            .order_by("order")
            .stream()
        )
        return [doc.to_dict() for doc in docs]
    
    async def _update_chapter(
        self,
        book_id: str,
        chapter_id: str,
        data: dict[str, Any],
    ) -> None:
        """Update chapter document in Firestore."""
        (
            self.firestore_client
            .collection("books")
            .document(book_id)
            .collection("chapters")
            .document(chapter_id)
            .update(data)
        )
    
    async def _store_extracted_pages(
        self,
        book_id: str,
        pages: list[PageModel],
    ) -> None:
        """Store extracted pages to GCS as JSON."""
        import json
        from google.cloud import storage
        
        gcs_client = storage.Client(project=settings.gcp_project_id)
        bucket = gcs_client.bucket(settings.gcs_bucket_text_extracted)
        
        pages_data = [
            {
                "page": p.page,
                "text": p.text,
                "source": p.source,
                "confidence": p.confidence,
            }
            for p in pages
        ]
        
        blob = bucket.blob(f"{book_id}/pages.json")
        blob.upload_from_string(
            json.dumps(pages_data),
            content_type="application/json",
        )
    
    async def _load_extracted_pages(self, book_id: str) -> list[PageModel]:
        """Load extracted pages from GCS."""
        import json
        from google.cloud import storage
        
        gcs_client = storage.Client(project=settings.gcp_project_id)
        bucket = gcs_client.bucket(settings.gcs_bucket_text_extracted)
        
        blob = bucket.blob(f"{book_id}/pages.json")
        
        try:
            content = blob.download_as_string()
            pages_data = json.loads(content)
            return [
                PageModel(
                    page=p["page"],
                    text=p["text"],
                    source=p["source"],
                    confidence=p["confidence"],
                )
                for p in pages_data
            ]
        except Exception as e:
            logger.error(f"Failed to load pages for book {book_id}: {e}")
            return []

    async def _store_chunks(
        self,
        job_id: str,
        chapter_id: str,
        chunks: list,
    ) -> None:
        """Store chunks in Firestore."""
        chunks_ref = (
            self.firestore_client
            .collection("jobs")
            .document(job_id)
            .collection("chunks")
        )
        
        for chunk in chunks:
            chunk_data = {
                "id": chunk.id,
                "jobId": job_id,
                "chapterId": chapter_id,
                "text": chunk.text,
                "textHash": chunk.text_hash,
                "order": chunk.order,
                "status": "PENDING",
                "audioPath": None,
                "retryCount": 0,
            }
            chunks_ref.document(chunk.id).set(chunk_data)
    
    async def _get_all_chunks(self, job_id: str) -> list[dict[str, Any]]:
        """Get all chunks for a job."""
        docs = (
            self.firestore_client
            .collection("jobs")
            .document(job_id)
            .collection("chunks")
            .stream()
        )
        return [doc.to_dict() for doc in docs]
    
    async def _get_chapter_chunks(
        self,
        job_id: str,
        chapter_id: str,
    ) -> list[dict[str, Any]]:
        """Get all chunks for a specific chapter."""
        docs = (
            self.firestore_client
            .collection("jobs")
            .document(job_id)
            .collection("chunks")
            .where("chapterId", "==", chapter_id)
            .stream()
        )
        return [doc.to_dict() for doc in docs]
    
    async def _update_chunk(
        self,
        job_id: str,
        chunk_id: str,
        data: dict[str, Any],
    ) -> None:
        """Update chunk document in Firestore."""
        (
            self.firestore_client
            .collection("jobs")
            .document(job_id)
            .collection("chunks")
            .document(chunk_id)
            .update(data)
        )
    
    def is_valid_transition(
        self,
        from_state: JobState,
        to_state: JobState,
    ) -> bool:
        """Check if a state transition is valid."""
        return to_state in VALID_TRANSITIONS.get(from_state, [])
    
    def get_valid_states(self) -> list[JobState]:
        """Get list of all valid job states."""
        return list(VALID_TRANSITIONS.keys())


# Singleton instance
_conversion_orchestrator_agent: Optional[ConversionOrchestratorAgent] = None


def get_conversion_orchestrator_agent() -> ConversionOrchestratorAgent:
    """Get or create the conversion orchestrator agent singleton."""
    global _conversion_orchestrator_agent
    if _conversion_orchestrator_agent is None:
        _conversion_orchestrator_agent = ConversionOrchestratorAgent()
    return _conversion_orchestrator_agent
