"""FastAPI application entry point."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routers import public, books, jobs, voices, chapters, pronunciation

app = FastAPI(
    title="PDF Audiobook Platform",
    description="AI-Agentic PDF to Audiobook conversion service",
    version="1.0.0",
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health_check() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "healthy"}


# Include routers
app.include_router(public.router, prefix="/public", tags=["public"])
app.include_router(books.router, prefix="/books", tags=["books"])
app.include_router(jobs.router, prefix="/jobs", tags=["jobs"])
app.include_router(voices.router, prefix="/voices", tags=["voices"])
app.include_router(chapters.router, prefix="/chapters", tags=["chapters"])
app.include_router(pronunciation.router, prefix="/pronunciation", tags=["pronunciation"])
