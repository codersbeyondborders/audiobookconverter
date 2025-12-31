"""Voices API endpoints."""

import uuid
from fastapi import APIRouter, HTTPException

from app.middleware.auth import CurrentUser, VerifiedUser
from app.models.schemas import (
    VoiceResponse,
    VoiceCloneRequest,
    VoiceSampleUploadRequest,
    SignedUrlResponse,
)
from app.services import firestore
from app.services.gcs import (
    generate_upload_signed_url,
    generate_download_signed_url,
    get_blob_path_for_voice_sample,
    check_blob_exists,
    delete_blobs,
)
from app.services.tts import tts_service, DEMO_VOICE_IDS
from app.config import settings

router = APIRouter()


@router.get("", response_model=list[VoiceResponse])
async def list_voices(user: CurrentUser) -> list[VoiceResponse]:
    """
    List user's voices (requires authentication).
    
    Returns both user's cloned voices and available demo voices.
    """
    # Get user's cloned voices
    user_voices = await firestore.get_user_voices(user.uid)
    
    # Build response with user voices
    voices = [
        VoiceResponse(
            id=voice["id"],
            owner_id=voice["ownerId"],
            name=voice["name"],
            is_demo=voice["isDemo"],
            created_at=voice["createdAt"],
        )
        for voice in user_voices
    ]
    
    # Add demo voices
    from datetime import datetime, timezone
    demo_created_at = datetime(2024, 1, 1, tzinfo=timezone.utc)
    
    for name, voice_id in DEMO_VOICE_IDS.items():
        voices.append(
            VoiceResponse(
                id=voice_id,
                owner_id="system",
                name=name.title(),
                is_demo=True,
                created_at=demo_created_at,
            )
        )
    
    return voices


@router.get("/{voice_id}", response_model=VoiceResponse)
async def get_voice(voice_id: str, user: CurrentUser) -> VoiceResponse:
    """Get a specific voice by ID."""
    # Check if it's a demo voice
    for name, demo_id in DEMO_VOICE_IDS.items():
        if demo_id == voice_id:
            from datetime import datetime, timezone
            return VoiceResponse(
                id=voice_id,
                owner_id="system",
                name=name.title(),
                is_demo=True,
                created_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
            )
    
    # Check user's voices
    voice = await firestore.get_voice(voice_id)
    if voice is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "resource/not-found",
                "message": f"Voice with ID {voice_id} not found",
            },
        )
    
    # Validate ownership
    if voice.get("ownerId") != user.uid:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "resource/forbidden",
                "message": "You do not have permission to access this voice",
            },
        )
    
    return VoiceResponse(
        id=voice["id"],
        owner_id=voice["ownerId"],
        name=voice["name"],
        is_demo=voice["isDemo"],
        created_at=voice["createdAt"],
    )


@router.post("/clone/upload-url", response_model=SignedUrlResponse)
async def get_clone_upload_url(
    request: VoiceSampleUploadRequest,
    user: VerifiedUser,
) -> SignedUrlResponse:
    """
    Get signed URL for voice sample upload (requires email verification).
    
    Returns a signed URL with 15-minute expiration for uploading audio samples.
    Supported formats: MP3, WAV, OGG.
    """
    # Validate content type
    allowed_content_types = ["audio/mpeg", "audio/wav", "audio/ogg", "audio/mp3"]
    if request.content_type not in allowed_content_types:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "validation/invalid-content-type",
                "message": f"Content type must be one of: {', '.join(allowed_content_types)}",
            },
        )
    
    # Generate blob path
    blob_path = get_blob_path_for_voice_sample(user.uid, request.filename)
    
    # Generate signed URL
    url, expires_at = generate_upload_signed_url(
        bucket_name=settings.gcs_bucket_voice_samples,
        blob_path=blob_path,
        content_type=request.content_type,
        expiration_minutes=15,
    )
    
    return SignedUrlResponse(url=url, expires_at=expires_at, blob_path=blob_path)


@router.post("/clone", response_model=VoiceResponse)
async def clone_voice(
    request: VoiceCloneRequest,
    user: VerifiedUser,
) -> VoiceResponse:
    """
    Initiate voice cloning (requires email verification).
    
    Creates a cloned voice using the provided audio samples.
    User must acknowledge consent before cloning.
    """
    # Validate consent
    if not request.consent_acknowledged:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "validation/consent-required",
                "message": "You must acknowledge consent to clone a voice",
            },
        )
    
    # Validate sample paths exist
    for sample_path in request.sample_paths:
        if not check_blob_exists(settings.gcs_bucket_voice_samples, sample_path):
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "validation/sample-not-found",
                    "message": f"Voice sample not found: {sample_path}",
                },
            )
    
    # Download samples from GCS and prepare for ElevenLabs
    from google.cloud import storage
    client = storage.Client(project=settings.gcp_project_id)
    bucket = client.bucket(settings.gcs_bucket_voice_samples)
    
    sample_files = []
    for sample_path in request.sample_paths:
        blob = bucket.blob(sample_path)
        content = blob.download_as_bytes()
        filename = sample_path.split("/")[-1]
        sample_files.append((filename, content))
    
    try:
        # Clone voice using ElevenLabs
        elevenlabs_voice_id = await tts_service.clone_voice(
            name=request.name,
            sample_files=sample_files,
        )
        
        # Create voice record in Firestore (store only the ElevenLabs voice ID)
        voice_id = str(uuid.uuid4())
        voice_data = await firestore.create_voice(
            voice_id=voice_id,
            owner_id=user.uid,
            name=request.name,
            elevenlabs_voice_id=elevenlabs_voice_id,
            is_demo=False,
        )
        
        # Clean up sample files from GCS (data minimization)
        delete_blobs(settings.gcs_bucket_voice_samples, request.sample_paths)
        
        return VoiceResponse(
            id=voice_data["id"],
            owner_id=voice_data["ownerId"],
            name=voice_data["name"],
            is_demo=voice_data["isDemo"],
            created_at=voice_data["createdAt"],
        )
        
    except Exception as e:
        # Clean up sample files on failure
        delete_blobs(settings.gcs_bucket_voice_samples, request.sample_paths)
        
        # Check for subscription-related errors
        error_str = str(e)
        if "can_not_use_instant_voice_cloning" in error_str or "subscription" in error_str.lower():
            raise HTTPException(
                status_code=402,
                detail={
                    "code": "subscription/upgrade-required",
                    "message": "Voice cloning requires an upgraded ElevenLabs subscription. Please upgrade your plan to use this feature.",
                },
            )
        
        raise HTTPException(
            status_code=500,
            detail={
                "code": "processing/voice-clone-failed",
                "message": f"Failed to clone voice: {str(e)}",
            },
        )


@router.delete("/{voice_id}")
async def delete_voice(voice_id: str, user: VerifiedUser) -> dict:
    """
    Delete a cloned voice (requires email verification).
    
    Cannot delete demo voices.
    """
    # Check if it's a demo voice
    if voice_id in DEMO_VOICE_IDS.values():
        raise HTTPException(
            status_code=400,
            detail={
                "code": "validation/cannot-delete-demo",
                "message": "Cannot delete demo voices",
            },
        )
    
    # Get voice from Firestore
    voice = await firestore.get_voice(voice_id)
    if voice is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "resource/not-found",
                "message": f"Voice with ID {voice_id} not found",
            },
        )
    
    # Validate ownership
    if voice.get("ownerId") != user.uid:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "resource/forbidden",
                "message": "You do not have permission to delete this voice",
            },
        )
    
    try:
        # Delete from ElevenLabs
        elevenlabs_voice_id = voice.get("elevenLabsVoiceId")
        if elevenlabs_voice_id:
            await tts_service.delete_voice(elevenlabs_voice_id)
        
        # Delete from Firestore
        await firestore.delete_voice(voice_id)
        
        return {"message": "Voice deleted successfully"}
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail={
                "code": "processing/voice-delete-failed",
                "message": f"Failed to delete voice: {str(e)}",
            },
        )
