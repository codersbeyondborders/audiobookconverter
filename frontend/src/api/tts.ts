// TTS API client

import { API_BASE_URL, API_ENDPOINTS } from './config';

export interface TTSSettings {
  stability: number;
  similarity_boost: number;
  style: number;
}

export interface TTSPreviewRequest {
  text: string;
  voice_id: string;
  settings: TTSSettings;
}

export interface DemoVoice {
  name: string;
  voice_id: string;
}

export interface DemoVoicesResponse {
  voices: DemoVoice[];
}

export interface APIError {
  code: string;
  message: string;
  details?: Record<string, unknown>;
}

/**
 * Generate TTS preview audio
 * Returns a Blob containing the audio data
 */
export async function generateTTSPreview(request: TTSPreviewRequest): Promise<Blob> {
  const response = await fetch(`${API_BASE_URL}${API_ENDPOINTS.TTS_PREVIEW}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(request),
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail?.message || 'Failed to generate preview');
  }

  return response.blob();
}

/**
 * Fetch list of available demo voices
 */
export async function fetchDemoVoices(): Promise<DemoVoice[]> {
  const response = await fetch(`${API_BASE_URL}${API_ENDPOINTS.DEMO_VOICES}`);

  if (!response.ok) {
    throw new Error('Failed to fetch demo voices');
  }

  const data: DemoVoicesResponse = await response.json();
  return data.voices;
}
