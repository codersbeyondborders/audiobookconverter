// Pronunciation API client

import { API_BASE_URL } from './config';

export interface PronunciationRule {
  term: string;
  pronunciation: string;
}

export interface PronunciationDictionaryResponse {
  rules: PronunciationRule[];
  total_rules: number;
}

export interface TermSuggestion {
  term: string;
  category: string;
  occurrences: number;
  context_sample: string;
}

export interface SuggestionsResponse {
  suggestions: TermSuggestion[];
  total_terms_found: number;
  terms_already_in_dictionary: number;
}

export interface ApplyPreviewResponse {
  original_text: string;
  modified_text: string;
  applied_rules: PronunciationRule[];
  text_changed: boolean;
}

export interface AffectedChunk {
  chunk_id: string;
  chapter_id: string;
  term: string;
}

export interface AffectedChunksResponse {
  affected_chunks: AffectedChunk[];
  total_affected: number;
}

/**
 * Get user's pronunciation dictionary
 */
export async function getPronunciationDictionary(
  token: string
): Promise<PronunciationDictionaryResponse> {
  const response = await fetch(`${API_BASE_URL}/pronunciation/dictionary`, {
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail?.message || 'Failed to fetch dictionary');
  }

  return response.json();
}

/**
 * Add or update a pronunciation rule
 */
export async function addPronunciationRule(
  term: string,
  pronunciation: string,
  token: string
): Promise<PronunciationRule> {
  const response = await fetch(`${API_BASE_URL}/pronunciation/dictionary`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ term, pronunciation }),
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail?.message || 'Failed to add rule');
  }

  return response.json();
}

/**
 * Bulk update pronunciation rules
 */
export async function bulkUpdateRules(
  rules: PronunciationRule[],
  token: string
): Promise<PronunciationDictionaryResponse> {
  const response = await fetch(`${API_BASE_URL}/pronunciation/dictionary/bulk`, {
    method: 'PUT',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ rules }),
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail?.message || 'Failed to update rules');
  }

  return response.json();
}

/**
 * Delete a pronunciation rule
 */
export async function deletePronunciationRule(
  term: string,
  token: string
): Promise<void> {
  const response = await fetch(
    `${API_BASE_URL}/pronunciation/dictionary/${encodeURIComponent(term)}`,
    {
      method: 'DELETE',
      headers: {
        Authorization: `Bearer ${token}`,
      },
    }
  );

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail?.message || 'Failed to delete rule');
  }
}

/**
 * Bulk delete pronunciation rules
 */
export async function bulkDeleteRules(
  terms: string[],
  token: string
): Promise<{ deleted_count: number }> {
  const response = await fetch(
    `${API_BASE_URL}/pronunciation/dictionary/delete-bulk`,
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({ terms }),
    }
  );

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail?.message || 'Failed to delete rules');
  }

  return response.json();
}

/**
 * Preview pronunciation application on text
 */
export async function previewPronunciation(
  text: string,
  token: string
): Promise<ApplyPreviewResponse> {
  const response = await fetch(`${API_BASE_URL}/pronunciation/preview`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ text }),
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail?.message || 'Failed to preview');
  }

  return response.json();
}

/**
 * Get term suggestions from text
 */
export async function getTermSuggestions(
  text: string,
  token: string
): Promise<SuggestionsResponse> {
  const response = await fetch(`${API_BASE_URL}/pronunciation/suggestions`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ text }),
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail?.message || 'Failed to get suggestions');
  }

  return response.json();
}

/**
 * Get chunks affected by pronunciation changes
 */
export async function getAffectedChunks(
  jobId: string,
  terms: string[],
  token: string
): Promise<AffectedChunksResponse> {
  const termsParam = terms.join(',');
  const response = await fetch(
    `${API_BASE_URL}/pronunciation/jobs/${jobId}/affected-chunks?terms=${encodeURIComponent(termsParam)}`,
    {
      headers: {
        Authorization: `Bearer ${token}`,
      },
    }
  );

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail?.message || 'Failed to get affected chunks');
  }

  return response.json();
}
