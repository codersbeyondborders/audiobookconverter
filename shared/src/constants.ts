// Application constants

// TTS Settings
export const TTS_PREVIEW_CHAR_LIMIT = 500;
export const TTS_CHUNK_CHAR_LIMIT = 5000;
export const TTS_MIN_STABILITY = 0;
export const TTS_MAX_STABILITY = 1;
export const TTS_MIN_SIMILARITY = 0;
export const TTS_MAX_SIMILARITY = 1;
export const TTS_MIN_STYLE = 0;
export const TTS_MAX_STYLE = 1;

// Rate Limiting
export const PREVIEW_RATE_LIMIT_PER_MINUTE = 10;
export const PREVIEW_RATE_LIMIT_BURST = 3;

// OCR Settings
export const OCR_TEXT_DENSITY_THRESHOLD = 0.3;
export const OCR_CONFIDENCE_THRESHOLD = 0.7;

// Job Settings
export const MAX_RETRY_ATTEMPTS = 3;
export const CHUNK_SIZE_REDUCTION_FACTOR = 0.5;

// GCS Buckets
export const GCS_BUCKETS = {
  PDF_INPUT: 'pdf-input',
  TEXT_EXTRACTED: 'text-extracted',
  AUDIO_FINAL: 'audio-final',
  AUDIO_TEMP: 'audio-temp',
} as const;

// Firestore Collections
export const COLLECTIONS = {
  USERS: 'users',
  BOOKS: 'books',
  CHAPTERS: 'chapters',
  JOBS: 'jobs',
  CHUNKS: 'chunks',
  VOICES: 'voices',
} as const;

// Job States
export const JOB_STATES = [
  'VALIDATING',
  'EXTRACTING',
  'SEGMENTING',
  'CHUNKING',
  'TTS',
  'STITCHING',
  'READY',
  'FAILED',
] as const;

// Book Statuses
export const BOOK_STATUSES = [
  'UPLOADING',
  'PROCESSING',
  'READY',
  'FAILED',
] as const;

// Chunk Statuses
export const CHUNK_STATUSES = [
  'PENDING',
  'PROCESSING',
  'COMPLETED',
  'FAILED',
] as const;

// PDF Classifications
export const PDF_CLASSIFICATIONS = [
  'DIGITAL',
  'SCANNED',
  'HYBRID',
] as const;

// Extraction Sources
export const EXTRACTION_SOURCES = [
  'NATIVE',
  'OCR',
] as const;
