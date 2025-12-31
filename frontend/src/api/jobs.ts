// Jobs API client

import { API_BASE_URL } from './config';

export type JobState =
  | 'VALIDATING'
  | 'EXTRACTING'
  | 'SEGMENTING'
  | 'CHUNKING'
  | 'TTS'
  | 'STITCHING'
  | 'READY'
  | 'FAILED';

export interface TTSSettings {
  stability: number;
  similarity_boost: number;
  style: number;
}

export interface JobError {
  code: string;
  message: string;
  details?: Record<string, unknown>;
}

export interface JobResponse {
  id: string;
  book_id: string;
  owner_id: string;
  state: JobState;
  voice_id: string;
  settings: TTSSettings;
  error: JobError | null;
  created_at: string;
  updated_at: string;
}

export interface JobCreateRequest {
  book_id: string;
  voice_id: string;
  settings?: TTSSettings;
}

/**
 * Create a new conversion job
 */
export async function createJob(
  request: JobCreateRequest,
  token: string
): Promise<JobResponse> {
  const response = await fetch(`${API_BASE_URL}/jobs`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify(request),
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail?.message || 'Failed to create job');
  }

  return response.json();
}

/**
 * Get job status
 */
export async function getJob(
  jobId: string,
  token: string
): Promise<JobResponse> {
  const response = await fetch(`${API_BASE_URL}/jobs/${jobId}`, {
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail?.message || 'Failed to get job');
  }

  return response.json();
}

/**
 * Retry a failed job
 */
export async function retryJob(
  jobId: string,
  token: string
): Promise<JobResponse> {
  const response = await fetch(`${API_BASE_URL}/jobs/${jobId}/retry`, {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail?.message || 'Failed to retry job');
  }

  return response.json();
}

// Job state metadata for UI
export const JOB_STATE_INFO: Record<JobState, { label: string; description: string; progress: number }> = {
  VALIDATING: {
    label: 'Validating',
    description: 'Checking PDF file structure and security',
    progress: 10,
  },
  EXTRACTING: {
    label: 'Extracting Text',
    description: 'Extracting text from PDF pages',
    progress: 25,
  },
  SEGMENTING: {
    label: 'Detecting Chapters',
    description: 'Identifying chapter boundaries',
    progress: 40,
  },
  CHUNKING: {
    label: 'Preparing Text',
    description: 'Splitting text into audio segments',
    progress: 55,
  },
  TTS: {
    label: 'Generating Audio',
    description: 'Converting text to speech',
    progress: 70,
  },
  STITCHING: {
    label: 'Finalizing',
    description: 'Combining audio into chapters',
    progress: 90,
  },
  READY: {
    label: 'Complete',
    description: 'Your audiobook is ready!',
    progress: 100,
  },
  FAILED: {
    label: 'Failed',
    description: 'An error occurred during conversion',
    progress: 0,
  },
};
