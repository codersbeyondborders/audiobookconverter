"""Public API endpoints (no authentication required)."""

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse, Response

from app.config import settings
from app.models.schemas import TTSPreviewRequest, ErrorResponse
from app.services.tts import tts_service, is_demo_voice, get_cache_key
from app.services.rate_limiter import RateLimiter
from app.services.cache import preview_cache

router = APIRouter()

# Initialize rate limiter with settings
rate_limiter = RateLimiter(
    requests_per_minute=settings.preview_rate_limit_per_minute,
    burst_limit=settings.preview_rate_limit_burst,
)


def get_client_ip(request: Request) -> str:
    """Extract client IP from request, handling proxies."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client:
        return request.client.host
    return "unknown"


@router.post("/tts/preview")
async def tts_preview(
    request: Request,
    body: TTSPreviewRequest,
) -> Response:
    """
    Generate TTS preview with streaming audio.
    
    Only demo voices allowed for unauthenticated users.
    Character limit enforced. Rate limited by IP.
    Results cached by content hash.
    """
    client_ip = get_client_ip(request)
    
    # Check rate limit
    rate_result = rate_limiter.check(client_ip)
    if not rate_result.allowed:
        raise HTTPException(
            status_code=429,
            detail=ErrorResponse(
                code="rate-limit/exceeded",
                message="Rate limit exceeded. Please try again later.",
                details={"retry_after": rate_result.retry_after},
            ).model_dump(),
            headers={"Retry-After": str(rate_result.retry_after)},
        )
    
    # Validate character limit
    if len(body.text) > settings.tts_preview_char_limit:
        raise HTTPException(
            status_code=400,
            detail=ErrorResponse(
                code="validation/failed",
                message=f"Text exceeds maximum length of {settings.tts_preview_char_limit} characters",
                details={
                    "max_length": settings.tts_preview_char_limit,
                    "actual_length": len(body.text),
                },
            ).model_dump(),
        )
    
    # Validate text is not empty
    if not body.text.strip():
        raise HTTPException(
            status_code=400,
            detail=ErrorResponse(
                code="validation/failed",
                message="Text cannot be empty",
            ).model_dump(),
        )
    
    # Validate voice is a demo voice
    if not is_demo_voice(body.voice_id):
        raise HTTPException(
            status_code=400,
            detail=ErrorResponse(
                code="validation/failed",
                message="Only demo voices are allowed for preview",
                details={"voice_id": body.voice_id},
            ).model_dump(),
        )
    
    # Check cache
    cache_key = get_cache_key(body.text, body.voice_id, body.settings)
    cached_audio = preview_cache.get(cache_key)
    
    if cached_audio is not None:
        return Response(
            content=cached_audio,
            media_type="audio/mpeg",
            headers={
                "X-Cache": "HIT",
                "X-RateLimit-Remaining": str(rate_result.remaining),
            },
        )
    
    # Generate new audio via streaming
    async def generate_and_cache():
        chunks = []
        async for chunk in tts_service.generate_preview_stream(
            text=body.text,
            voice_id=body.voice_id,
            tts_settings=body.settings,
        ):
            chunks.append(chunk)
            yield chunk
        
        complete_audio = b"".join(chunks)
        preview_cache.set(cache_key, complete_audio)
    
    return StreamingResponse(
        generate_and_cache(),
        media_type="audio/mpeg",
        headers={
            "X-Cache": "MISS",
            "X-RateLimit-Remaining": str(rate_result.remaining),
        },
    )


@router.get("/voices/demo")
async def list_demo_voices() -> dict:
    """List available demo voices for preview."""
    from app.services.tts import DEMO_VOICE_IDS
    
    return {
        "voices": [
            {"name": name, "voice_id": voice_id}
            for name, voice_id in DEMO_VOICE_IDS.items()
        ]
    }
