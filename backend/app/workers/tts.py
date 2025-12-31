"""TTS Worker for processing text chunks using ElevenLabs long-form API."""

import asyncio
import io
import logging
from dataclasses import dataclass
from typing import Optional

from elevenlabs import ElevenLabs
from elevenlabs.core import ApiError
from google.cloud import storage

from app.config import settings
from app.models.schemas import TTSSettings


logger = logging.getLogger(__name__)


# Default retry configuration
DEFAULT_MAX_RETRIES = 3
DEFAULT_BASE_DELAY = 1.0  # seconds
DEFAULT_MAX_DELAY = 30.0  # seconds


@dataclass
class TTSResult:
    """Result from TTS processing of a chunk."""
    
    gcs_path: str
    duration_seconds: float
    chunk_id: str
    success: bool
    error_message: Optional[str] = None


@dataclass
class RetryConfig:
    """Configuration for retry behavior."""
    
    max_retries: int = DEFAULT_MAX_RETRIES
    base_delay: float = DEFAULT_BASE_DELAY
    max_delay: float = DEFAULT_MAX_DELAY


class TTSWorker:
    """
    Worker for text-to-speech conversion using ElevenLabs.
    
    Calls ElevenLabs API for audio generation.
    Uses long-form API for production chunks.
    Implements retry with exponential backoff.
    Stores audio chunks to GCS.
    """
    
    def __init__(self, retry_config: Optional[RetryConfig] = None):
        """
        Initialize the TTS worker.
        
        Args:
            retry_config: Configuration for retry behavior.
                         Defaults to standard exponential backoff.
        """
        self._elevenlabs_client: Optional[ElevenLabs] = None
        self._gcs_client: Optional[storage.Client] = None
        self.retry_config = retry_config or RetryConfig()
    
    @property
    def elevenlabs_client(self) -> ElevenLabs:
        """Get or initialize ElevenLabs client."""
        if self._elevenlabs_client is None:
            self._elevenlabs_client = ElevenLabs(api_key=settings.elevenlabs_api_key)
        return self._elevenlabs_client
    
    @property
    def gcs_client(self) -> storage.Client:
        """Get or initialize GCS client."""
        if self._gcs_client is None:
            self._gcs_client = storage.Client(project=settings.gcp_project_id)
        return self._gcs_client

    async def generate(
        self,
        chunk_id: str,
        text: str,
        voice_id: str,
        job_id: str,
        tts_settings: Optional[TTSSettings] = None,
    ) -> TTSResult:
        """
        Generate audio for a text chunk using ElevenLabs long-form API.
        
        Args:
            chunk_id: Unique identifier for the chunk
            text: Text content to convert to speech
            voice_id: ElevenLabs voice ID to use
            job_id: Job ID for organizing storage
            tts_settings: TTS configuration settings
            
        Returns:
            TTSResult with GCS path and metadata
        """
        if tts_settings is None:
            tts_settings = TTSSettings()
        
        # Generate audio with retry
        audio_bytes = await self._generate_with_retry(
            text=text,
            voice_id=voice_id,
            tts_settings=tts_settings,
            chunk_id=chunk_id,
        )
        
        if audio_bytes is None:
            return TTSResult(
                gcs_path="",
                duration_seconds=0.0,
                chunk_id=chunk_id,
                success=False,
                error_message="Failed to generate audio after max retries",
            )
        
        # Store to GCS
        gcs_path = self._get_chunk_gcs_path(job_id, chunk_id)
        await self._upload_to_gcs(audio_bytes, gcs_path)
        
        # Estimate duration (rough estimate: ~150 words per minute)
        # More accurate duration would require parsing the audio file
        word_count = len(text.split())
        estimated_duration = (word_count / 150) * 60  # seconds
        
        return TTSResult(
            gcs_path=gcs_path,
            duration_seconds=estimated_duration,
            chunk_id=chunk_id,
            success=True,
        )
    
    async def _generate_with_retry(
        self,
        text: str,
        voice_id: str,
        tts_settings: TTSSettings,
        chunk_id: str,
    ) -> Optional[bytes]:
        """
        Generate audio with exponential backoff retry.
        
        Args:
            text: Text to convert
            voice_id: Voice ID to use
            tts_settings: TTS settings
            chunk_id: Chunk ID for logging
            
        Returns:
            Audio bytes if successful, None if all retries failed
        """
        last_error: Optional[Exception] = None
        
        for attempt in range(self.retry_config.max_retries + 1):
            try:
                return await self._call_elevenlabs_api(
                    text=text,
                    voice_id=voice_id,
                    tts_settings=tts_settings,
                )
            except ApiError as e:
                last_error = e
                
                # Don't retry on client errors (4xx) except rate limits
                if hasattr(e, 'status_code'):
                    if 400 <= e.status_code < 500 and e.status_code != 429:
                        logger.error(
                            f"TTS API client error for chunk {chunk_id}: {e}"
                        )
                        break
                
                if attempt < self.retry_config.max_retries:
                    delay = self._calculate_backoff_delay(attempt)
                    logger.warning(
                        f"TTS API error for chunk {chunk_id}, "
                        f"attempt {attempt + 1}/{self.retry_config.max_retries + 1}, "
                        f"retrying in {delay:.1f}s: {e}"
                    )
                    await asyncio.sleep(delay)
                else:
                    logger.error(
                        f"TTS API failed for chunk {chunk_id} "
                        f"after {self.retry_config.max_retries + 1} attempts: {e}"
                    )
            except Exception as e:
                last_error = e
                logger.error(f"Unexpected error for chunk {chunk_id}: {e}")
                
                if attempt < self.retry_config.max_retries:
                    delay = self._calculate_backoff_delay(attempt)
                    await asyncio.sleep(delay)
                else:
                    break
        
        return None

    async def _call_elevenlabs_api(
        self,
        text: str,
        voice_id: str,
        tts_settings: TTSSettings,
    ) -> bytes:
        """
        Call ElevenLabs API to generate audio.
        
        Uses the text-to-speech convert method for long-form content.
        
        Args:
            text: Text to convert
            voice_id: Voice ID to use
            tts_settings: TTS settings
            
        Returns:
            Audio bytes (MP3 format)
            
        Raises:
            ApiError: If API call fails
        """
        # Use the standard convert method which returns complete audio
        # This is suitable for chunk-based processing
        audio_generator = self.elevenlabs_client.text_to_speech.convert(
            voice_id=voice_id,
            text=text,
            model_id="eleven_multilingual_v2",
            voice_settings={
                "stability": tts_settings.stability,
                "similarity_boost": tts_settings.similarity_boost,
                "style": tts_settings.style,
            },
            output_format="mp3_44100_128",
        )
        
        # Collect all audio bytes from the generator
        audio_chunks = []
        for chunk in audio_generator:
            if chunk:
                audio_chunks.append(chunk)
        
        return b"".join(audio_chunks)
    
    def _calculate_backoff_delay(self, attempt: int) -> float:
        """
        Calculate exponential backoff delay with jitter.
        
        Args:
            attempt: Current attempt number (0-indexed)
            
        Returns:
            Delay in seconds
        """
        import random
        
        # Exponential backoff: base_delay * 2^attempt
        delay = self.retry_config.base_delay * (2 ** attempt)
        
        # Add jitter (±25%)
        jitter = delay * 0.25 * (2 * random.random() - 1)
        delay += jitter
        
        # Cap at max delay
        return min(delay, self.retry_config.max_delay)
    
    def _get_chunk_gcs_path(self, job_id: str, chunk_id: str) -> str:
        """
        Generate GCS path for storing a chunk's audio.
        
        Args:
            job_id: Job ID
            chunk_id: Chunk ID
            
        Returns:
            GCS blob path
        """
        return f"{job_id}/chunks/{chunk_id}.mp3"
    
    async def _upload_to_gcs(self, audio_bytes: bytes, blob_path: str) -> None:
        """
        Upload audio bytes to GCS.
        
        Args:
            audio_bytes: Audio data to upload
            blob_path: Path within the bucket
        """
        bucket = self.gcs_client.bucket(settings.gcs_bucket_audio_temp)
        blob = bucket.blob(blob_path)
        
        # Upload with content type
        blob.upload_from_string(
            audio_bytes,
            content_type="audio/mpeg",
        )
        
        logger.info(f"Uploaded audio chunk to gs://{settings.gcs_bucket_audio_temp}/{blob_path}")
    
    async def generate_batch(
        self,
        chunks: list[tuple[str, str]],  # List of (chunk_id, text)
        voice_id: str,
        job_id: str,
        tts_settings: Optional[TTSSettings] = None,
        concurrency: int = 3,
    ) -> list[TTSResult]:
        """
        Generate audio for multiple chunks with controlled concurrency.
        
        Args:
            chunks: List of (chunk_id, text) tuples
            voice_id: Voice ID to use
            job_id: Job ID for storage
            tts_settings: TTS settings
            concurrency: Maximum concurrent API calls
            
        Returns:
            List of TTSResult for each chunk
        """
        semaphore = asyncio.Semaphore(concurrency)
        
        async def process_chunk(chunk_id: str, text: str) -> TTSResult:
            async with semaphore:
                return await self.generate(
                    chunk_id=chunk_id,
                    text=text,
                    voice_id=voice_id,
                    job_id=job_id,
                    tts_settings=tts_settings,
                )
        
        tasks = [
            process_chunk(chunk_id, text)
            for chunk_id, text in chunks
        ]
        
        return await asyncio.gather(*tasks)


# Singleton instance
_tts_worker: Optional[TTSWorker] = None


def get_tts_worker() -> TTSWorker:
    """Get or create the TTS worker singleton."""
    global _tts_worker
    if _tts_worker is None:
        _tts_worker = TTSWorker()
    return _tts_worker
