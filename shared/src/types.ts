// Shared TypeScript types for PDF Audiobook Platform

import {
  JOB_STATES,
  BOOK_STATUSES,
  CHUNK_STATUSES,
  PDF_CLASSIFICATIONS,
  EXTRACTION_SOURCES,
} from './constants';

// Utility types
export type JobState = typeof JOB_STATES[number];
export type BookStatus = typeof BOOK_STATUSES[number];
export type ChunkStatus = typeof CHUNK_STATUSES[number];
export type PdfClassification = typeof PDF_CLASSIFICATIONS[number];
export type ExtractionSource = typeof EXTRACTION_SOURCES[number];

// User
export interface User {
  uid: string;
  email: string;
  emailVerified: boolean;
  createdAt: Date;
  pronunciationDictionary: Record<string, string>;
}

// Book
export interface Book {
  id: string;
  ownerId: string;
  title: string;
  author?: string;
  status: BookStatus;
  pdfPath: string;
  coverUrl?: string;
  createdAt: Date;
  updatedAt: Date;
}

// Chapter
export interface Chapter {
  id: string;
  bookId: string;
  title: string;
  startPage: number;
  endPage: number;
  audioPath?: string;
  duration?: number;
  order: number;
}

// Job
export interface Job {
  id: string;
  bookId: string;
  ownerId: string;
  state: JobState;
  voiceId: string;
  settings: TTSSettings;
  checkpoint?: Checkpoint;
  error?: ErrorDetails;
  createdAt: Date;
  updatedAt: Date;
}

// Chunk
export interface Chunk {
  id: string;
  jobId: string;
  chapterId: string;
  text: string;
  textHash: string;
  order: number;
  status: ChunkStatus;
  audioPath?: string;
  retryCount: number;
}

// Voice
export interface Voice {
  id: string;
  ownerId: string;
  name: string;
  elevenLabsVoiceId: string;
  isDemo: boolean;
  createdAt: Date;
}

// TTS Settings
export interface TTSSettings {
  stability: number;
  similarityBoost: number;
  style: number;
}

// Checkpoint for recovery
export interface Checkpoint {
  state: JobState;
  completedChunks: string[];
  lastSuccessfulPage?: number;
  timestamp: Date;
}

// Error details for diagnosis
export interface ErrorDetails {
  code: string;
  message: string;
  context: Record<string, unknown>;
  timestamp: Date;
}

// Page extraction model
export interface PageModel {
  page: number;
  text: string;
  source: ExtractionSource;
  confidence: number;
}

// PDF Validation Result
export interface PdfValidationResult {
  type: PdfClassification;
  requiresOCR: boolean;
  pageCount: number;
  warnings: string[];
  errors: string[];
}

// TTS Preview Request
export interface TTSPreviewRequest {
  text: string;
  voiceId: string;
  settings: TTSSettings;
}

// API Error Response
export interface APIError {
  code: string;
  message: string;
  details?: Record<string, unknown>;
}

// Signed URL Response
export interface SignedUrlResponse {
  url: string;
  expiresAt: Date;
}

// Chapter Segmentation Result
export interface ChapterSegment {
  title: string;
  startPage: number;
  endPage: number;
}

// Recovery Action
export type RecoveryAction =
  | { type: 'RETRY' }
  | { type: 'REDUCE_SIZE'; newSize: number }
  | { type: 'SANITIZE' }
  | { type: 'SWITCH_STRATEGY'; strategy: string }
  | { type: 'FAIL'; reason: string };

// Chunk Planning
export interface ChunkModel {
  id: string;
  chapterId: string;
  text: string;
  textHash: string;
  order: number;
}

export interface ChunkPlanResult {
  chunks: ChunkModel[];
  totalCharacters: number;
  chapterId: string;
}
