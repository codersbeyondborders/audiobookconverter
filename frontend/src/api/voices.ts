// Voices API client

import { API_BASE_URL } from './config';

export interface VoiceResponse {
  id: string;
  owner_id: string;
  name: string;
  is_demo: boolean;
  created_at: string;
}

export interface VoiceSampleUploadRequest {
  filename: string;
  content_type: string;
}

export interface SignedUrlWithPathResponse {
  url: string;
  expires_at: string;
  blob_path: string;
}

export interface VoiceCloneRequest {
  name: string;
  sample_paths: string[];
  consent_acknowledged: boolean;
}

/**
 * Get list of user's voices (including demo voices)
 */
export async function getVoices(token: string): Promise<VoiceResponse[]> {
  const response = await fetch(`${API_BASE_URL}/voices`, {
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail?.message || 'Failed to fetch voices');
  }

  return response.json();
}

/**
 * Get a specific voice by ID
 */
export async function getVoice(
  voiceId: string,
  token: string
): Promise<VoiceResponse> {
  const response = await fetch(`${API_BASE_URL}/voices/${voiceId}`, {
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail?.message || 'Failed to fetch voice');
  }

  return response.json();
}

/**
 * Get signed URL for voice sample upload
 */
export async function getVoiceSampleUploadUrl(
  request: VoiceSampleUploadRequest,
  token: string
): Promise<SignedUrlWithPathResponse> {
  const response = await fetch(`${API_BASE_URL}/voices/clone/upload-url`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify(request),
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail?.message || 'Failed to get upload URL');
  }

  return response.json();
}

/**
 * Upload voice sample to signed URL
 */
export async function uploadVoiceSampleToSignedUrl(
  signedUrl: string,
  file: File,
  contentType: string,
  onProgress?: (progress: number) => void
): Promise<void> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();

    xhr.upload.addEventListener('progress', (event) => {
      if (event.lengthComputable && onProgress) {
        const progress = Math.round((event.loaded / event.total) * 100);
        onProgress(progress);
      }
    });

    xhr.addEventListener('load', () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve();
      } else {
        reject(new Error(`Upload failed with status ${xhr.status}`));
      }
    });

    xhr.addEventListener('error', () => {
      reject(new Error('Upload failed'));
    });

    xhr.open('PUT', signedUrl);
    xhr.setRequestHeader('Content-Type', contentType);
    xhr.send(file);
  });
}

/**
 * Clone a voice using uploaded samples
 */
export async function cloneVoice(
  request: VoiceCloneRequest,
  token: string
): Promise<VoiceResponse> {
  const response = await fetch(`${API_BASE_URL}/voices/clone`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify(request),
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail?.message || 'Failed to clone voice');
  }

  return response.json();
}

/**
 * Delete a cloned voice
 */
export async function deleteVoice(
  voiceId: string,
  token: string
): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/voices/${voiceId}`, {
    method: 'DELETE',
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail?.message || 'Failed to delete voice');
  }
}
