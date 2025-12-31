// Chapters API client

import { API_BASE_URL } from './config';

export interface ChapterResponse {
  id: string;
  book_id: string;
  title: string;
  start_page: number;
  end_page: number;
  audio_path: string | null;
  duration: number | null;
  order: number;
}

export interface SignedUrlResponse {
  url: string;
  expires_at: string;
}

/**
 * Get all chapters for a book
 */
export async function getChapters(
  bookId: string,
  token: string
): Promise<ChapterResponse[]> {
  const response = await fetch(
    `${API_BASE_URL}/chapters?book_id=${encodeURIComponent(bookId)}`,
    {
      headers: {
        Authorization: `Bearer ${token}`,
      },
    }
  );

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail?.message || 'Failed to fetch chapters');
  }

  return response.json();
}

/**
 * Get signed URL for chapter audio playback
 */
export async function getChapterAudioUrl(
  chapterId: string,
  bookId: string,
  token: string
): Promise<SignedUrlResponse> {
  const response = await fetch(
    `${API_BASE_URL}/chapters/${chapterId}/audio-url?book_id=${encodeURIComponent(bookId)}`,
    {
      headers: {
        Authorization: `Bearer ${token}`,
      },
    }
  );

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail?.message || 'Failed to get audio URL');
  }

  return response.json();
}
