// Books API client

import { API_BASE_URL } from './config';

export interface BookCreateRequest {
  title: string;
  author?: string;
}

export interface BookResponse {
  id: string;
  owner_id: string;
  title: string;
  author: string | null;
  status: string;
  pdf_path: string;
  cover_url: string | null;
  created_at: string;
  updated_at: string;
}

export interface SignedUrlApiResponse {
  url: string;
  expires_at: string;
}

export interface PdfValidationApiResponse {
  type: 'DIGITAL' | 'SCANNED' | 'HYBRID';
  requires_ocr: boolean;
  page_count: number;
  warnings: string[];
  errors: string[];
}

/**
 * Create a new book record
 */
export async function createBook(
  request: BookCreateRequest,
  token: string
): Promise<BookResponse> {
  const response = await fetch(`${API_BASE_URL}/books`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify(request),
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail?.message || 'Failed to create book');
  }

  return response.json();
}

/**
 * Get a single book by ID
 */
export async function getBook(
  bookId: string,
  token: string
): Promise<BookResponse> {
  const response = await fetch(`${API_BASE_URL}/books/${bookId}`, {
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail?.message || 'Failed to fetch book');
  }

  return response.json();
}

/**
 * Get signed URL for PDF upload
 */
export async function getUploadUrl(
  bookId: string,
  token: string
): Promise<SignedUrlApiResponse> {
  const response = await fetch(`${API_BASE_URL}/books/${bookId}/upload-url`, {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail?.message || 'Failed to get upload URL');
  }

  return response.json();
}

/**
 * Upload PDF file to signed URL
 */
export async function uploadPdfToSignedUrl(
  signedUrl: string,
  file: File,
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
    xhr.setRequestHeader('Content-Type', 'application/pdf');
    xhr.send(file);
  });
}

/**
 * Validate uploaded PDF
 */
export async function validatePdf(
  bookId: string,
  token: string
): Promise<PdfValidationApiResponse> {
  const response = await fetch(`${API_BASE_URL}/books/${bookId}/validate`, {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail?.message || 'Failed to validate PDF');
  }

  return response.json();
}

/**
 * Get user's books
 */
export async function getUserBooks(token: string): Promise<BookResponse[]> {
  const response = await fetch(`${API_BASE_URL}/books/user`, {
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail?.message || 'Failed to fetch books');
  }

  return response.json();
}

/**
 * Public book list item (for browse page)
 */
export interface PublicBookResponse {
  id: string;
  title: string;
  author: string | null;
  status: string;
  cover_url: string | null;
  created_at: string;
}

/**
 * Get public books (no auth required)
 */
export async function getPublicBooks(
  status?: string,
  limit?: number
): Promise<PublicBookResponse[]> {
  const params = new URLSearchParams();
  if (status) params.append('status', status);
  if (limit) params.append('limit', limit.toString());
  
  const queryString = params.toString();
  const url = `${API_BASE_URL}/books${queryString ? `?${queryString}` : ''}`;
  
  const response = await fetch(url);

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail?.message || 'Failed to fetch books');
  }

  return response.json();
}

/**
 * Public book detail response (for public viewing)
 */
export interface PublicBookDetailResponse {
  id: string;
  title: string;
  author: string | null;
  status: string;
  cover_url: string | null;
  created_at: string;
  chapter_count: number;
}

/**
 * Get public book details (no auth required)
 */
export async function getPublicBookDetail(
  bookId: string
): Promise<PublicBookDetailResponse> {
  const response = await fetch(`${API_BASE_URL}/books/public/${bookId}`);

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail?.message || 'Failed to fetch book details');
  }

  return response.json();
}
