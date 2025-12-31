"""Application configuration."""

from functools import lru_cache
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # App
    app_name: str = "PDF Audiobook Platform"
    debug: bool = False

    # CORS - will be overridden by CORS_ORIGINS env var in production
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:3000"]
    
    # Cloud Run
    port: int = 8080

    # Firebase
    firebase_project_id: str = ""
    firebase_credentials_path: str = ""

    # Google Cloud
    gcp_project_id: str = ""
    gcs_bucket_pdf_input: str = "pdf-input"
    gcs_bucket_text_extracted: str = "text-extracted"
    gcs_bucket_audio_final: str = "audio-final"
    gcs_bucket_audio_temp: str = "audio-temp"
    gcs_bucket_voice_samples: str = "voice-samples"

    # Document AI
    document_ai_processor_id: str = ""
    document_ai_location: str = "us"

    # ElevenLabs
    elevenlabs_api_key: str = ""

    # Gemini
    gemini_api_key: str = ""

    # Rate Limiting
    preview_rate_limit_per_minute: int = 10
    preview_rate_limit_burst: int = 3

    # TTS
    tts_preview_char_limit: int = 500
    tts_chunk_char_limit: int = 5000

    # CDN
    cdn_base_url: str = ""

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


settings = get_settings()
