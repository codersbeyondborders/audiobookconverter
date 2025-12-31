// API configuration

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

export const API_ENDPOINTS = {
  // Public endpoints
  TTS_PREVIEW: '/public/tts/preview',
  DEMO_VOICES: '/public/voices/demo',
  
  // Books endpoints
  BOOKS: '/books',
  BOOK: (bookId: string) => `/books/${bookId}`,
  BOOK_UPLOAD_URL: (bookId: string) => `/books/${bookId}/upload-url`,
  BOOK_VALIDATE: (bookId: string) => `/books/${bookId}/validate`,
  
  // Jobs endpoints
  JOBS: '/jobs',
  JOB: (jobId: string) => `/jobs/${jobId}`,
  JOB_RETRY: (jobId: string) => `/jobs/${jobId}/retry`,
  
  // Chapters endpoints
  CHAPTERS: '/chapters',
  CHAPTER_AUDIO_URL: (chapterId: string) => `/chapters/${chapterId}/audio-url`,
  
  // Voices endpoints
  VOICES: '/voices',
  VOICE: (voiceId: string) => `/voices/${voiceId}`,
  VOICE_CLONE_UPLOAD_URL: '/voices/clone/upload-url',
  VOICE_CLONE: '/voices/clone',
} as const;

