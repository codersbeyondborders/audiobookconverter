"""Recovery Agent for handling failures with adaptive strategies.

This agent implements recovery strategies for various failure scenarios:
- TTS failures: text sanitization, chunk size reduction
- OCR failures: strategy switching
- Stitching failures: retry affected chapters

Requirements: 11.1, 11.2, 11.3, 11.4, 11.5
"""

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

from google.cloud import firestore

from app.config import settings
from app.models.schemas import PageModel


logger = logging.getLogger(__name__)


class RecoveryAction(str, Enum):
    """Actions that can be taken during recovery."""
    
    RETRY = "RETRY"  # Simple retry with same parameters
    SANITIZE = "SANITIZE"  # Sanitize text and retry
    REDUCE_SIZE = "REDUCE_SIZE"  # Reduce chunk size and retry
    SWITCH_STRATEGY = "SWITCH_STRATEGY"  # Switch extraction strategy
    RETRY_CHAPTER = "RETRY_CHAPTER"  # Retry only affected chapter
    FAIL = "FAIL"  # Mark as failed, no more recovery possible


class FailureType(str, Enum):
    """Types of failures that can occur."""
    
    TTS_TIMEOUT = "TTS_TIMEOUT"
    TTS_CONTENT_ERROR = "TTS_CONTENT_ERROR"
    TTS_CHUNK_TOO_LARGE = "TTS_CHUNK_TOO_LARGE"
    TTS_RATE_LIMIT = "TTS_RATE_LIMIT"
    TTS_UNKNOWN = "TTS_UNKNOWN"
    OCR_LOW_CONFIDENCE = "OCR_LOW_CONFIDENCE"
    OCR_FAILED = "OCR_FAILED"
    STITCH_FAILED = "STITCH_FAILED"
    EXTRACTION_FAILED = "EXTRACTION_FAILED"


# Recovery configuration
DEFAULT_MAX_TTS_RETRIES = 3
DEFAULT_MAX_SANITIZE_RETRIES = 2
DEFAULT_MAX_SIZE_REDUCTION_RETRIES = 2
DEFAULT_MAX_STITCH_RETRIES = 2
DEFAULT_OCR_CONFIDENCE_THRESHOLD = 0.5
DEFAULT_CHUNK_SIZE_REDUCTION_FACTOR = 0.5  # Reduce to 50% of original


@dataclass
class FailureContext:
    """Context information about a failure."""
    
    failure_type: FailureType
    job_id: str
    chunk_id: Optional[str] = None
    chapter_id: Optional[str] = None
    page_number: Optional[int] = None
    error_message: str = ""
    retry_count: int = 0
    sanitize_count: int = 0
    size_reduction_count: int = 0
    original_text: str = ""
    current_chunk_size: int = 0
    ocr_confidence: float = 0.0
    additional_context: dict[str, Any] = field(default_factory=dict)


@dataclass
class RecoveryResult:
    """Result of a recovery attempt."""
    
    action: RecoveryAction
    success: bool
    modified_text: Optional[str] = None
    new_chunk_size: Optional[int] = None
    new_strategy: Optional[str] = None
    message: str = ""
    should_update_checkpoint: bool = False


@dataclass
class RecoveryConfig:
    """Configuration for recovery behavior."""
    
    max_tts_retries: int = DEFAULT_MAX_TTS_RETRIES
    max_sanitize_retries: int = DEFAULT_MAX_SANITIZE_RETRIES
    max_size_reduction_retries: int = DEFAULT_MAX_SIZE_REDUCTION_RETRIES
    max_stitch_retries: int = DEFAULT_MAX_STITCH_RETRIES
    ocr_confidence_threshold: float = DEFAULT_OCR_CONFIDENCE_THRESHOLD
    chunk_size_reduction_factor: float = DEFAULT_CHUNK_SIZE_REDUCTION_FACTOR
    min_chunk_size: int = 500  # Minimum chunk size after reductions


class RecoveryAgent:
    """
    Handles failures with adaptive strategies.
    
    Recovery order for TTS failures:
    1. Simple retry (for transient errors)
    2. Sanitize text (remove problematic characters)
    3. Reduce chunk size (split into smaller pieces)
    4. Mark as FAILED
    
    Recovery for OCR failures:
    1. Switch extraction strategy (native <-> OCR)
    
    Recovery for stitching failures:
    1. Retry affected chapter only
    """
    
    def __init__(self, config: Optional[RecoveryConfig] = None):
        """
        Initialize the recovery agent.
        
        Args:
            config: Recovery configuration. Uses defaults if not provided.
        """
        self.config = config or RecoveryConfig()
        self._firestore_client: Optional[firestore.Client] = None
    
    @property
    def firestore_client(self) -> firestore.Client:
        """Get or initialize Firestore client."""
        if self._firestore_client is None:
            self._firestore_client = firestore.Client(
                project=settings.firebase_project_id
            )
        return self._firestore_client

    async def recover(self, failure: FailureContext) -> RecoveryResult:
        """
        Determine and execute the appropriate recovery action.
        
        Args:
            failure: Context about the failure
            
        Returns:
            RecoveryResult with the action taken and outcome
        """
        logger.info(
            f"Recovery requested for {failure.failure_type} "
            f"(job={failure.job_id}, chunk={failure.chunk_id})"
        )
        
        # Route to appropriate recovery handler
        if failure.failure_type in (
            FailureType.TTS_TIMEOUT,
            FailureType.TTS_RATE_LIMIT,
        ):
            return await self._recover_tts_transient(failure)
        
        elif failure.failure_type == FailureType.TTS_CONTENT_ERROR:
            return await self._recover_tts_content_error(failure)
        
        elif failure.failure_type == FailureType.TTS_CHUNK_TOO_LARGE:
            return await self._recover_tts_chunk_too_large(failure)
        
        elif failure.failure_type == FailureType.TTS_UNKNOWN:
            return await self._recover_tts_unknown(failure)
        
        elif failure.failure_type == FailureType.OCR_LOW_CONFIDENCE:
            return await self._recover_ocr_low_confidence(failure)
        
        elif failure.failure_type == FailureType.OCR_FAILED:
            return await self._recover_ocr_failed(failure)
        
        elif failure.failure_type == FailureType.STITCH_FAILED:
            return await self._recover_stitch_failed(failure)
        
        elif failure.failure_type == FailureType.EXTRACTION_FAILED:
            return await self._recover_extraction_failed(failure)
        
        else:
            logger.warning(f"Unknown failure type: {failure.failure_type}")
            return RecoveryResult(
                action=RecoveryAction.FAIL,
                success=False,
                message=f"Unknown failure type: {failure.failure_type}",
            )

    async def _recover_tts_transient(
        self, failure: FailureContext
    ) -> RecoveryResult:
        """
        Recover from transient TTS errors (timeout, rate limit).
        
        Strategy: Simple retry with exponential backoff.
        """
        if failure.retry_count < self.config.max_tts_retries:
            return RecoveryResult(
                action=RecoveryAction.RETRY,
                success=True,
                message=f"Retry {failure.retry_count + 1}/{self.config.max_tts_retries}",
                should_update_checkpoint=False,
            )
        
        # Max retries exceeded, try sanitization
        return await self._try_sanitization(failure)

    async def _recover_tts_content_error(
        self, failure: FailureContext
    ) -> RecoveryResult:
        """
        Recover from TTS content errors.
        
        Strategy: Sanitize text to remove problematic content.
        """
        return await self._try_sanitization(failure)

    async def _recover_tts_chunk_too_large(
        self, failure: FailureContext
    ) -> RecoveryResult:
        """
        Recover from chunk too large errors.
        
        Strategy: Reduce chunk size.
        """
        return await self._try_size_reduction(failure)

    async def _recover_tts_unknown(
        self, failure: FailureContext
    ) -> RecoveryResult:
        """
        Recover from unknown TTS errors.
        
        Strategy: Try sanitization first, then size reduction.
        """
        # First try sanitization
        if failure.sanitize_count < self.config.max_sanitize_retries:
            return await self._try_sanitization(failure)
        
        # Then try size reduction
        if failure.size_reduction_count < self.config.max_size_reduction_retries:
            return await self._try_size_reduction(failure)
        
        # All recovery options exhausted
        return RecoveryResult(
            action=RecoveryAction.FAIL,
            success=False,
            message="All TTS recovery options exhausted",
        )

    async def _try_sanitization(
        self, failure: FailureContext
    ) -> RecoveryResult:
        """
        Attempt text sanitization recovery.
        
        Sanitization removes:
        - Control characters
        - Excessive whitespace
        - Problematic Unicode characters
        - Very long words (potential encoding issues)
        """
        if failure.sanitize_count >= self.config.max_sanitize_retries:
            # Sanitization limit reached, try size reduction
            return await self._try_size_reduction(failure)
        
        if not failure.original_text:
            # No text available for sanitization, try size reduction instead
            return await self._try_size_reduction(failure)
        
        sanitized_text = self.sanitize_text(failure.original_text)
        
        if sanitized_text == failure.original_text:
            # No changes made, try size reduction instead
            return await self._try_size_reduction(failure)
        
        return RecoveryResult(
            action=RecoveryAction.SANITIZE,
            success=True,
            modified_text=sanitized_text,
            message=f"Text sanitized (attempt {failure.sanitize_count + 1})",
            should_update_checkpoint=True,
        )

    async def _try_size_reduction(
        self, failure: FailureContext
    ) -> RecoveryResult:
        """
        Attempt chunk size reduction recovery.
        
        Reduces the maximum chunk size to create smaller chunks.
        """
        if failure.size_reduction_count >= self.config.max_size_reduction_retries:
            return RecoveryResult(
                action=RecoveryAction.FAIL,
                success=False,
                message="Max size reduction attempts reached",
            )
        
        current_size = failure.current_chunk_size or settings.tts_chunk_char_limit
        new_size = int(current_size * self.config.chunk_size_reduction_factor)
        
        # Ensure we don't go below minimum
        if new_size < self.config.min_chunk_size:
            return RecoveryResult(
                action=RecoveryAction.FAIL,
                success=False,
                message=f"Chunk size would be below minimum ({self.config.min_chunk_size})",
            )
        
        return RecoveryResult(
            action=RecoveryAction.REDUCE_SIZE,
            success=True,
            new_chunk_size=new_size,
            message=f"Chunk size reduced from {current_size} to {new_size}",
            should_update_checkpoint=True,
        )

    async def _recover_ocr_low_confidence(
        self, failure: FailureContext
    ) -> RecoveryResult:
        """
        Recover from low OCR confidence.
        
        Strategy: Switch extraction strategy.
        """
        if failure.ocr_confidence < self.config.ocr_confidence_threshold:
            return RecoveryResult(
                action=RecoveryAction.SWITCH_STRATEGY,
                success=True,
                new_strategy="NATIVE",  # Try native extraction instead
                message=f"OCR confidence {failure.ocr_confidence:.2f} below threshold, switching to native",
                should_update_checkpoint=True,
            )
        
        return RecoveryResult(
            action=RecoveryAction.RETRY,
            success=True,
            message="OCR confidence acceptable, retrying",
        )

    async def _recover_ocr_failed(
        self, failure: FailureContext
    ) -> RecoveryResult:
        """
        Recover from OCR failure.
        
        Strategy: Switch to native extraction.
        """
        return RecoveryResult(
            action=RecoveryAction.SWITCH_STRATEGY,
            success=True,
            new_strategy="NATIVE",
            message="OCR failed, switching to native extraction",
            should_update_checkpoint=True,
        )

    async def _recover_stitch_failed(
        self, failure: FailureContext
    ) -> RecoveryResult:
        """
        Recover from stitching failure.
        
        Strategy: Retry only the affected chapter.
        """
        if failure.retry_count < self.config.max_stitch_retries:
            return RecoveryResult(
                action=RecoveryAction.RETRY_CHAPTER,
                success=True,
                message=f"Retrying chapter stitch (attempt {failure.retry_count + 1})",
                should_update_checkpoint=False,
            )
        
        return RecoveryResult(
            action=RecoveryAction.FAIL,
            success=False,
            message="Max stitch retry attempts reached",
        )

    async def _recover_extraction_failed(
        self, failure: FailureContext
    ) -> RecoveryResult:
        """
        Recover from extraction failure.
        
        Strategy: Switch extraction strategy.
        """
        current_strategy = failure.additional_context.get("current_strategy", "NATIVE")
        
        if current_strategy == "NATIVE":
            return RecoveryResult(
                action=RecoveryAction.SWITCH_STRATEGY,
                success=True,
                new_strategy="OCR",
                message="Native extraction failed, switching to OCR",
                should_update_checkpoint=True,
            )
        else:
            return RecoveryResult(
                action=RecoveryAction.FAIL,
                success=False,
                message="Both extraction strategies failed",
            )

    def sanitize_text(self, text: str) -> str:
        """
        Sanitize text for TTS processing.
        
        Removes or replaces:
        - Control characters (except newlines and tabs)
        - Excessive whitespace
        - Problematic Unicode characters
        - Very long "words" (likely encoding issues)
        - Multiple consecutive punctuation
        
        Args:
            text: Original text
            
        Returns:
            Sanitized text
        """
        if not text:
            return text
        
        # Remove control characters except newlines and tabs
        text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]', '', text)
        
        # Replace various Unicode dashes with standard hyphen
        text = re.sub(r'[\u2010-\u2015\u2212]', '-', text)
        
        # Replace various Unicode quotes with standard quotes
        text = re.sub(r'[\u2018\u2019\u201a\u201b]', "'", text)
        text = re.sub(r'[\u201c\u201d\u201e\u201f]', '"', text)
        
        # Replace ellipsis character with three dots
        text = text.replace('\u2026', '...')
        
        # Remove zero-width characters
        text = re.sub(r'[\u200b-\u200f\u2028-\u202f\ufeff]', '', text)
        
        # Collapse multiple spaces to single space
        text = re.sub(r' +', ' ', text)
        
        # Collapse multiple newlines to double newline (paragraph break)
        text = re.sub(r'\n{3,}', '\n\n', text)
        
        # Remove very long "words" (likely encoding issues or URLs)
        # Split, filter, rejoin
        words = text.split()
        filtered_words = []
        for word in words:
            if len(word) > 100:
                # Truncate very long words
                filtered_words.append(word[:50] + '...')
            else:
                filtered_words.append(word)
        text = ' '.join(filtered_words)
        
        # Remove multiple consecutive punctuation (except ellipsis)
        text = re.sub(r'([.!?]){4,}', r'\1\1\1', text)
        
        # Clean up spaces around punctuation
        text = re.sub(r'\s+([.!?,;:])', r'\1', text)
        text = re.sub(r'([.!?])\s*([.!?])', r'\1 \2', text)
        
        return text.strip()

    def classify_tts_error(self, error_message: str) -> FailureType:
        """
        Classify a TTS error message into a failure type.
        
        Args:
            error_message: Error message from TTS API
            
        Returns:
            Classified FailureType
        """
        error_lower = error_message.lower()
        
        if 'timeout' in error_lower or 'timed out' in error_lower:
            return FailureType.TTS_TIMEOUT
        
        if 'rate limit' in error_lower or '429' in error_lower:
            return FailureType.TTS_RATE_LIMIT
        
        if 'too long' in error_lower or 'too large' in error_lower:
            return FailureType.TTS_CHUNK_TOO_LARGE
        
        if any(term in error_lower for term in [
            'invalid', 'content', 'character', 'encoding', 'unicode'
        ]):
            return FailureType.TTS_CONTENT_ERROR
        
        return FailureType.TTS_UNKNOWN

    async def update_chunk_for_recovery(
        self,
        job_id: str,
        chunk_id: str,
        recovery_result: RecoveryResult,
        failure: FailureContext,
    ) -> None:
        """
        Update chunk document with recovery information.
        
        Args:
            job_id: Job ID
            chunk_id: Chunk ID
            recovery_result: Result of recovery attempt
            failure: Original failure context
        """
        update_data: dict[str, Any] = {
            "retryCount": failure.retry_count + 1,
            "lastRecoveryAction": recovery_result.action.value,
            "lastRecoveryMessage": recovery_result.message,
            "updatedAt": datetime.now(timezone.utc),
        }
        
        if recovery_result.action == RecoveryAction.SANITIZE:
            update_data["sanitizeCount"] = failure.sanitize_count + 1
            if recovery_result.modified_text:
                update_data["text"] = recovery_result.modified_text
                # Update hash for the new text
                import hashlib
                new_hash = hashlib.sha256(
                    recovery_result.modified_text.encode('utf-8')
                ).hexdigest()[:16]
                update_data["textHash"] = new_hash
        
        elif recovery_result.action == RecoveryAction.REDUCE_SIZE:
            update_data["sizeReductionCount"] = failure.size_reduction_count + 1
            if recovery_result.new_chunk_size:
                update_data["maxChunkSize"] = recovery_result.new_chunk_size
        
        elif recovery_result.action == RecoveryAction.FAIL:
            update_data["status"] = "FAILED"
            update_data["errorMessage"] = recovery_result.message
        
        # Update in Firestore
        (
            self.firestore_client
            .collection("jobs")
            .document(job_id)
            .collection("chunks")
            .document(chunk_id)
            .update(update_data)
        )
        
        logger.info(
            f"Updated chunk {chunk_id} with recovery action {recovery_result.action}"
        )

    async def mark_job_failed(
        self,
        job_id: str,
        error_code: str,
        error_message: str,
        context: dict[str, Any],
    ) -> None:
        """
        Mark a job as FAILED with error details.
        
        Args:
            job_id: Job ID
            error_code: Error code for the failure
            error_message: Human-readable error message
            context: Additional context about the failure
        """
        error_data = {
            "code": error_code,
            "message": error_message,
            "context": context,
            "timestamp": datetime.now(timezone.utc),
        }
        
        self.firestore_client.collection("jobs").document(job_id).update({
            "state": "FAILED",
            "error": error_data,
            "updatedAt": datetime.now(timezone.utc),
        })
        
        logger.error(f"Job {job_id} marked as FAILED: {error_code} - {error_message}")

    def should_continue_recovery(self, failure: FailureContext) -> bool:
        """
        Check if recovery should continue or give up.
        
        Args:
            failure: Current failure context
            
        Returns:
            True if more recovery attempts should be made
        """
        total_attempts = (
            failure.retry_count +
            failure.sanitize_count +
            failure.size_reduction_count
        )
        
        max_total = (
            self.config.max_tts_retries +
            self.config.max_sanitize_retries +
            self.config.max_size_reduction_retries
        )
        
        return total_attempts < max_total


# Singleton instance
_recovery_agent: Optional[RecoveryAgent] = None


def get_recovery_agent() -> RecoveryAgent:
    """Get or create the recovery agent singleton."""
    global _recovery_agent
    if _recovery_agent is None:
        _recovery_agent = RecoveryAgent()
    return _recovery_agent
