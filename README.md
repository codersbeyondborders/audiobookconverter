# PDF Audiobook Platform

AI-Agentic system that converts PDF books into high-quality audiobooks.

## Architecture

- **Frontend**: React + Tailwind + Firebase Auth
- **Backend**: FastAPI + Google ADK
- **Workers**: OCR (Document AI), TTS (ElevenLabs), Stitch (ffmpeg)
- **Storage**: GCS + Firestore + CDN

## Project Structure

```
├── frontend/          # React + Tailwind web app
├── backend/           # FastAPI + Google ADK agents
├── shared/            # Shared TypeScript types
└── infrastructure/    # Terraform/gcloud configs
```

## Getting Started

### Prerequisites

- Node.js >= 18
- Python >= 3.11
- Google Cloud SDK
- Firebase CLI

### Installation

```bash
# Install frontend dependencies
npm install

# Install backend dependencies
cd backend
poetry install
```

### Development

```bash
# Frontend
npm run frontend:dev

# Backend
cd backend
poetry run uvicorn app.main:app --reload
```

## Services

- **Google Document AI**: OCR for scanned PDFs
- **Google Gemini**: Chapter segmentation
- **ElevenLabs**: Text-to-speech and voice cloning
