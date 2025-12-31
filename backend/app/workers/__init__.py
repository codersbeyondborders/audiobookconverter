# Worker Services

from app.workers.ocr import OCRWorker, OCRResult, get_ocr_worker
from app.workers.tts import TTSWorker, TTSResult, RetryConfig, get_tts_worker

# Handle stitch worker import gracefully for Python 3.13+ where audioop was removed
try:
    from app.workers.stitch import StitchWorker, StitchResult, get_stitch_worker
    STITCH_AVAILABLE = True
except ImportError:
    STITCH_AVAILABLE = False
    StitchWorker = None  # type: ignore
    StitchResult = None  # type: ignore
    get_stitch_worker = None  # type: ignore

__all__ = [
    "OCRWorker",
    "OCRResult",
    "get_ocr_worker",
    "TTSWorker",
    "TTSResult",
    "RetryConfig",
    "get_tts_worker",
    "StitchWorker",
    "StitchResult",
    "get_stitch_worker",
    "STITCH_AVAILABLE",
]
