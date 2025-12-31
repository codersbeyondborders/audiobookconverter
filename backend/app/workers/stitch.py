"""Stitch Worker for combining audio chunks into chapter files."""

import asyncio
import io
import logging
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, TYPE_CHECKING

from google.cloud import storage

from app.config import settings

# Handle pydub import gracefully for Python 3.13+ where audioop was removed
try:
    from pydub import AudioSegment
    PYDUB_AVAILABLE = True
except ImportError:
    PYDUB_AVAILABLE = False
    AudioSegment = None  # type: ignore


logger = logging.getLogger(__name__)


@dataclass
class StitchResult:
    """Result from stitching audio chunks into a chapter."""
    
    chapter_id: str
    gcs_path: str
    duration_seconds: float
    success: bool
    error_message: Optional[str] = None
    chunks_deleted: int = 0


class StitchWorker:
    """
    Worker for combining audio chunks into chapter files.
    
    Uses pydub for audio processing.
    Stores final chapter MP3 to GCS.
    Deletes temporary chunk files after successful stitching.
    """
    
    def __init__(self):
        """Initialize the stitch worker."""
        self._gcs_client: Optional[storage.Client] = None
    
    @property
    def gcs_client(self) -> storage.Client:
        """Get or initialize GCS client."""
        if self._gcs_client is None:
            self._gcs_client = storage.Client(project=settings.gcp_project_id)
        return self._gcs_client
    
    async def stitch_chapter(
        self,
        chunk_paths: list[str],
        book_id: str,
        chapter_id: str,
        job_id: str,
        delete_chunks: bool = True,
    ) -> StitchResult:
        """
        Combine audio chunks into a single chapter MP3 file.
        
        Args:
            chunk_paths: List of GCS paths to audio chunks (in order)
            book_id: Book ID for final storage location
            chapter_id: Chapter ID
            job_id: Job ID (for temp storage location)
            delete_chunks: Whether to delete temp chunks after stitching
            
        Returns:
            StitchResult with chapter audio path and metadata
        """
        if not chunk_paths:
            return StitchResult(
                chapter_id=chapter_id,
                gcs_path="",
                duration_seconds=0.0,
                success=False,
                error_message="No chunks provided for stitching",
            )
        
        try:
            # Download all chunks
            audio_segments = await self._download_chunks(chunk_paths, job_id)
            
            if not audio_segments:
                return StitchResult(
                    chapter_id=chapter_id,
                    gcs_path="",
                    duration_seconds=0.0,
                    success=False,
                    error_message="Failed to download audio chunks",
                )
            
            # Combine audio segments
            combined = await self._combine_segments(audio_segments)
            
            # Export to MP3 bytes
            mp3_bytes = await self._export_to_mp3(combined)
            
            # Upload to final location
            final_path = self._get_chapter_gcs_path(book_id, chapter_id)
            await self._upload_chapter(mp3_bytes, final_path)
            
            # Calculate duration
            duration_seconds = len(combined) / 1000.0  # pydub uses milliseconds
            
            # Delete temporary chunks if requested
            chunks_deleted = 0
            if delete_chunks:
                chunks_deleted = await self._delete_temp_chunks(chunk_paths, job_id)
            
            return StitchResult(
                chapter_id=chapter_id,
                gcs_path=final_path,
                duration_seconds=duration_seconds,
                success=True,
                chunks_deleted=chunks_deleted,
            )
            
        except Exception as e:
            logger.error(f"Failed to stitch chapter {chapter_id}: {e}")
            return StitchResult(
                chapter_id=chapter_id,
                gcs_path="",
                duration_seconds=0.0,
                success=False,
                error_message=str(e),
            )

    async def _download_chunks(
        self,
        chunk_paths: list[str],
        job_id: str,
    ) -> list[AudioSegment]:
        """
        Download audio chunks from GCS.
        
        Args:
            chunk_paths: List of chunk blob paths
            job_id: Job ID for constructing full paths
            
        Returns:
            List of AudioSegment objects in order
        """
        segments: list[AudioSegment] = []
        bucket = self.gcs_client.bucket(settings.gcs_bucket_audio_temp)
        
        for chunk_path in chunk_paths:
            try:
                blob = bucket.blob(chunk_path)
                audio_bytes = blob.download_as_bytes()
                
                # Load audio from bytes
                audio_io = io.BytesIO(audio_bytes)
                segment = AudioSegment.from_mp3(audio_io)
                segments.append(segment)
                
                logger.debug(f"Downloaded chunk: {chunk_path}")
                
            except Exception as e:
                logger.error(f"Failed to download chunk {chunk_path}: {e}")
                raise
        
        return segments
    
    async def _combine_segments(
        self,
        segments: list[AudioSegment],
    ) -> AudioSegment:
        """
        Combine multiple audio segments into one.
        
        Args:
            segments: List of AudioSegment objects
            
        Returns:
            Combined AudioSegment
        """
        if not segments:
            raise ValueError("No segments to combine")
        
        # Start with the first segment
        combined = segments[0]
        
        # Append remaining segments
        for segment in segments[1:]:
            combined = combined + segment
        
        return combined
    
    async def _export_to_mp3(
        self,
        audio: AudioSegment,
        bitrate: str = "128k",
    ) -> bytes:
        """
        Export AudioSegment to MP3 bytes.
        
        Args:
            audio: AudioSegment to export
            bitrate: MP3 bitrate (default: 128k)
            
        Returns:
            MP3 audio bytes
        """
        buffer = io.BytesIO()
        audio.export(
            buffer,
            format="mp3",
            bitrate=bitrate,
            parameters=["-q:a", "2"],  # High quality VBR
        )
        buffer.seek(0)
        return buffer.read()
    
    def _get_chapter_gcs_path(self, book_id: str, chapter_id: str) -> str:
        """
        Generate GCS path for storing chapter audio.
        
        Args:
            book_id: Book ID
            chapter_id: Chapter ID
            
        Returns:
            GCS blob path
        """
        return f"{book_id}/chapters/{chapter_id}.mp3"
    
    async def _upload_chapter(self, audio_bytes: bytes, blob_path: str) -> None:
        """
        Upload chapter audio to final GCS bucket.
        
        Args:
            audio_bytes: MP3 audio data
            blob_path: Path within the bucket
        """
        bucket = self.gcs_client.bucket(settings.gcs_bucket_audio_final)
        blob = bucket.blob(blob_path)
        
        blob.upload_from_string(
            audio_bytes,
            content_type="audio/mpeg",
        )
        
        logger.info(
            f"Uploaded chapter audio to "
            f"gs://{settings.gcs_bucket_audio_final}/{blob_path}"
        )

    async def _delete_temp_chunks(
        self,
        chunk_paths: list[str],
        job_id: str,
    ) -> int:
        """
        Delete temporary chunk files from GCS.
        
        Args:
            chunk_paths: List of chunk blob paths
            job_id: Job ID
            
        Returns:
            Number of chunks successfully deleted
        """
        bucket = self.gcs_client.bucket(settings.gcs_bucket_audio_temp)
        deleted_count = 0
        
        for chunk_path in chunk_paths:
            try:
                blob = bucket.blob(chunk_path)
                blob.delete()
                deleted_count += 1
                logger.debug(f"Deleted temp chunk: {chunk_path}")
            except Exception as e:
                logger.warning(f"Failed to delete temp chunk {chunk_path}: {e}")
        
        logger.info(
            f"Deleted {deleted_count}/{len(chunk_paths)} "
            f"temporary chunks for job {job_id}"
        )
        
        return deleted_count
    
    async def stitch_multiple_chapters(
        self,
        chapters: list[tuple[str, list[str]]],  # List of (chapter_id, chunk_paths)
        book_id: str,
        job_id: str,
        delete_chunks: bool = True,
    ) -> list[StitchResult]:
        """
        Stitch multiple chapters sequentially.
        
        Args:
            chapters: List of (chapter_id, chunk_paths) tuples
            book_id: Book ID
            job_id: Job ID
            delete_chunks: Whether to delete temp chunks
            
        Returns:
            List of StitchResult for each chapter
        """
        results: list[StitchResult] = []
        
        for chapter_id, chunk_paths in chapters:
            result = await self.stitch_chapter(
                chunk_paths=chunk_paths,
                book_id=book_id,
                chapter_id=chapter_id,
                job_id=job_id,
                delete_chunks=delete_chunks,
            )
            results.append(result)
        
        return results
    
    async def cleanup_job_temp_files(self, job_id: str) -> int:
        """
        Clean up all temporary files for a job.
        
        Useful for cleanup after job completion or failure.
        
        Args:
            job_id: Job ID
            
        Returns:
            Number of files deleted
        """
        bucket = self.gcs_client.bucket(settings.gcs_bucket_audio_temp)
        prefix = f"{job_id}/"
        
        deleted_count = 0
        blobs = bucket.list_blobs(prefix=prefix)
        
        for blob in blobs:
            try:
                blob.delete()
                deleted_count += 1
            except Exception as e:
                logger.warning(f"Failed to delete {blob.name}: {e}")
        
        logger.info(f"Cleaned up {deleted_count} temp files for job {job_id}")
        return deleted_count


# Singleton instance
_stitch_worker: Optional[StitchWorker] = None


def get_stitch_worker() -> StitchWorker:
    """Get or create the stitch worker singleton."""
    global _stitch_worker
    if _stitch_worker is None:
        _stitch_worker = StitchWorker()
    return _stitch_worker
