# PDF Audiobook Backend

FastAPI backend with Google ADK agents for PDF to Audiobook conversion.

## Setup

```bash
# Install dependencies
poetry install

# Copy environment file
cp .env.example .env
# Edit .env with your credentials

# Run development server
poetry run uvicorn app.main:app --reload
```

## Testing

```bash
# Run tests
poetry run pytest

# Run with coverage
poetry run pytest --cov=app

# Run property-based tests
poetry run pytest -v -k "property"
```

## Project Structure

```
app/
├── main.py           # FastAPI app entry point
├── config.py         # Settings and configuration
├── routers/          # API endpoints
├── models/           # Pydantic schemas
├── agents/           # Google ADK agents
├── workers/          # OCR, TTS, Stitch workers
└── services/         # Business logic
tests/
├── conftest.py       # Pytest fixtures
└── test_*.py         # Test files
```
