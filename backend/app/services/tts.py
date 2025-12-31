"""TTS service for ElevenLabs integration."""

import hashlib
from typing import AsyncIterator

from elevenlabs import ElevenLabs
from elevenlabs.core import ApiError

from app.config import settings
from app.models.schemas import TTSSettings


# Demo voice IDs from ElevenLabs
DEMO_VOICE_IDS = {
    "rachel": "21m00Tcm4TlvDq8ikWAM",
    "drew": "29vD33N1CtxCmqQRPOHJ",
    "clyde": "2EiwWnXFnvU5JabPnv8n",
    "paul": "5Q0t7uMcjvnagumLfvZi",
    "domi": "AZnzlk1XvdvUeBnXmlld",
    "dave": "CYw3kZ02Hs0563khs1Fj",
    "fin": "D38z5RcWu1voky8WS1ja",
    "sarah": "EXAVITQu4vr4xnSDxMaL",
    "antoni": "ErXwobaYiN019PkySvjV",
    "thomas": "GBv7mTt0atIp3Br8iCZE",
    "charlie": "IKne3meq5aSn9XLyUdCD",
    "emily": "LcfcDJNUP1GQjkzn1xUU",
    "elli": "MF3mGyEYCl7XYWbV9V6O",
    "callum": "N2lVS1w4EtoT3dr4eOWO",
    "patrick": "ODq5zmih8GrVes37Dizd",
    "harry": "SOYHLrjzK2X1ezoPC6cr",
    "liam": "TX3LPaxmHKxFdv7VOQHJ",
    "dorothy": "ThT5KcBeYPX3keUQqHPh",
    "josh": "TxGEqnHWrfWFTfGW9XjX",
    "arnold": "VR6AewLTigWG4xSOukaG",
    "charlotte": "XB0fDUnXU5powFXDhCwa",
    "matilda": "XrExE9yKIg1WjnnlVkGX",
    "matthew": "Yko7PKs6WkxO6TG53ozs",
    "james": "ZQe5CZNOzWyzPSCn5a3c",
    "joseph": "Zlb1dXrM653N07WRdFW3",
    "jeremy": "bVMeCyTHy58xNoL34h3p",
    "michael": "flq6f7yk4E4fJM5XTYuZ",
    "ethan": "g5CIjZEefAph4nQFvHAz",
    "gigi": "jBpfuIE2acCO8z3wKNLl",
    "freya": "jsCqWAovK2LkecY7zXl4",
    "grace": "oWAxZDx7w5VEj9dCyTzz",
    "daniel": "onwK4e9ZLuTAKqWW03F9",
    "lily": "pFZP5JQG7iQjIQuC4Bku",
    "serena": "pMsXgVXv3BLzUgSXRplE",
    "adam": "pNInz6obpgDQGcFmaJgB",
    "nicole": "piTKgcLEGmPE4e6mEKli",
    "bill": "pqHfZKP75CvOlQylNhV4",
    "jessie": "t0jbNlBVZ17f02VDIeMI",
    "sam": "yoZ06aMxZJJ28mfd3POQ",
    "glinda": "z9fAnlkpzviPz146aGWa",
    "giovanni": "zcAOhNBS3c14rBihAFp1",
    "mimi": "zrHiDhphv9ZnVXBqCLjz",
}


def is_demo_voice(voice_id: str) -> bool:
    """Check if a voice ID is a demo voice."""
    return voice_id in DEMO_VOICE_IDS.values()


def get_cache_key(text: str, voice_id: str, settings: TTSSettings) -> str:
    """Generate a cache key from text, voice ID, and settings."""
    content = f"{text}|{voice_id}|{settings.stability}|{settings.similarity_boost}|{settings.style}"
    return hashlib.sha256(content.encode()).hexdigest()


class TTSService:
    """Service for text-to-speech operations using ElevenLabs."""

    def __init__(self):
        self._client: ElevenLabs | None = None

    @property
    def client(self) -> ElevenLabs:
        """Get or create ElevenLabs client."""
        if self._client is None:
            self._client = ElevenLabs(api_key=settings.elevenlabs_api_key)
        return self._client

    async def generate_preview_stream(
        self,
        text: str,
        voice_id: str,
        tts_settings: TTSSettings,
    ) -> AsyncIterator[bytes]:
        """
        Generate streaming audio for TTS preview.
        
        Args:
            text: Text to convert to speech
            voice_id: ElevenLabs voice ID
            tts_settings: TTS configuration settings
            
        Yields:
            Audio chunks as bytes
            
        Raises:
            ApiError: If ElevenLabs API call fails
        """
        from elevenlabs import VoiceSettings
        
        try:
            # Use the streaming API for preview
            audio_stream = self.client.text_to_speech.stream(
                voice_id=voice_id,
                text=text,
                model_id="eleven_multilingual_v2",
                voice_settings=VoiceSettings(
                    stability=tts_settings.stability,
                    similarity_boost=tts_settings.similarity_boost,
                    style=tts_settings.style,
                ),
            )
            
            # Yield chunks from the stream
            for chunk in audio_stream:
                if chunk:
                    yield chunk
                    
        except ApiError as e:
            raise e

    async def clone_voice(
        self,
        name: str,
        sample_files: list[tuple[str, bytes]],
        description: str | None = None,
    ) -> str:
        """
        Clone a voice using ElevenLabs API.
        
        Args:
            name: Name for the cloned voice
            sample_files: List of (filename, file_bytes) tuples
            description: Optional description for the voice
            
        Returns:
            ElevenLabs voice ID for the cloned voice
            
        Raises:
            ApiError: If ElevenLabs API call fails
        """
        from io import BytesIO
        
        try:
            # Convert sample files to BytesIO objects
            files = [BytesIO(file_bytes) for _, file_bytes in sample_files]
            
            # Create voice using ElevenLabs SDK (IVC = Instant Voice Clone)
            voice = self.client.voices.ivc.create(
                name=name,
                files=files,
            )
            return voice.voice_id
        except ApiError as e:
            raise e

    async def delete_voice(self, voice_id: str) -> bool:
        """
        Delete a cloned voice from ElevenLabs.
        
        Args:
            voice_id: ElevenLabs voice ID to delete
            
        Returns:
            True if deleted successfully
            
        Raises:
            ApiError: If ElevenLabs API call fails
        """
        try:
            self.client.voices.delete(voice_id=voice_id)
            return True
        except ApiError as e:
            raise e

    def get_voice_info(self, voice_id: str) -> dict | None:
        """
        Get information about a voice from ElevenLabs.
        
        Args:
            voice_id: ElevenLabs voice ID
            
        Returns:
            Voice information dict or None if not found
        """
        try:
            voice = self.client.voices.get(voice_id=voice_id)
            return {
                "voice_id": voice.voice_id,
                "name": voice.name,
                "category": voice.category,
            }
        except ApiError:
            return None


# Singleton instance
tts_service = TTSService()
