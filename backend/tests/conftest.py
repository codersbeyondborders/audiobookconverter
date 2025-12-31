"""Pytest configuration and fixtures."""

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client() -> TestClient:
    """Create test client."""
    return TestClient(app)


@pytest.fixture
def sample_tts_settings() -> dict:
    """Sample TTS settings."""
    return {
        "stability": 0.5,
        "similarity_boost": 0.75,
        "style": 0.0,
    }
