import { useState, useEffect, useCallback } from 'react';
import type { PronunciationRule, TermSuggestion } from '../../api/pronunciation';
import {
  getPronunciationDictionary,
  addPronunciationRule,
  deletePronunciationRule,
  previewPronunciation,
  getTermSuggestions,
} from '../../api/pronunciation';
import { useAuth } from '../../contexts/AuthContext';

type LoadingState = 'loading' | 'loaded' | 'error';
type Tab = 'dictionary' | 'preview' | 'suggestions';

export function PronunciationPage() {
  const { user } = useAuth();
  const [loadingState, setLoadingState] = useState<LoadingState>('loading');
  const [error, setError] = useState<string | null>(null);
  const [rules, setRules] = useState<PronunciationRule[]>([]);
  const [activeTab, setActiveTab] = useState<Tab>('dictionary');

  // Add/Edit form state
  const [newTerm, setNewTerm] = useState('');
  const [newPronunciation, setNewPronunciation] = useState('');
  const [isAdding, setIsAdding] = useState(false);
  const [editingTerm, setEditingTerm] = useState<string | null>(null);

  // Preview state
  const [previewText, setPreviewText] = useState('');
  const [previewResult, setPreviewResult] = useState<{
    original: string;
    modified: string;
    applied: PronunciationRule[];
    changed: boolean;
  } | null>(null);
  const [isPreviewing, setIsPreviewing] = useState(false);

  // Suggestions state
  const [suggestionsText, setSuggestionsText] = useState('');
  const [suggestions, setSuggestions] = useState<TermSuggestion[]>([]);
  const [isLoadingSuggestions, setIsLoadingSuggestions] = useState(false);

  // Delete confirmation
  const [deleteConfirmTerm, setDeleteConfirmTerm] = useState<string | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  // Search/filter
  const [searchQuery, setSearchQuery] = useState('');

  const loadDictionary = useCallback(async () => {
    if (!user) return;

    setLoadingState('loading');
    setError(null);

    try {
      const token = await user.getIdToken();
      const data = await getPronunciationDictionary(token);
      setRules(data.rules);
      setLoadingState('loaded');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load dictionary');
      setLoadingState('error');
    }
  }, [user]);

  useEffect(() => {
    loadDictionary();
  }, [loadDictionary]);

  const handleAddRule = async () => {
    if (!user || !newTerm.trim() || !newPronunciation.trim()) return;

    setIsAdding(true);
    setError(null);

    try {
      const token = await user.getIdToken();
      await addPronunciationRule(newTerm.trim(), newPronunciation.trim(), token);
      
      // Update local state
      const existingIndex = rules.findIndex(
        (r) => r.term.toLowerCase() === newTerm.trim().toLowerCase()
      );
      
      if (existingIndex >= 0) {
        setRules((prev) =>
          prev.map((r, i) =>
            i === existingIndex
              ? { term: newTerm.trim(), pronunciation: newPronunciation.trim() }
              : r
          )
        );
      } else {
        setRules((prev) => [
          ...prev,
          { term: newTerm.trim(), pronunciation: newPronunciation.trim() },
        ]);
      }

      setNewTerm('');
      setNewPronunciation('');
      setEditingTerm(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to add rule');
    } finally {
      setIsAdding(false);
    }
  };

  const handleDeleteRule = async (term: string) => {
    if (!user) return;

    setIsDeleting(true);

    try {
      const token = await user.getIdToken();
      await deletePronunciationRule(term, token);
      setRules((prev) => prev.filter((r) => r.term !== term));
      setDeleteConfirmTerm(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete rule');
    } finally {
      setIsDeleting(false);
    }
  };

  const handleEditRule = (rule: PronunciationRule) => {
    setNewTerm(rule.term);
    setNewPronunciation(rule.pronunciation);
    setEditingTerm(rule.term);
  };

  const handlePreview = async () => {
    if (!user || !previewText.trim()) return;

    setIsPreviewing(true);
    setError(null);

    try {
      const token = await user.getIdToken();
      const result = await previewPronunciation(previewText.trim(), token);
      setPreviewResult({
        original: result.original_text,
        modified: result.modified_text,
        applied: result.applied_rules,
        changed: result.text_changed,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to preview');
    } finally {
      setIsPreviewing(false);
    }
  };

  const handleGetSuggestions = async () => {
    if (!user || !suggestionsText.trim()) return;

    setIsLoadingSuggestions(true);
    setError(null);

    try {
      const token = await user.getIdToken();
      const result = await getTermSuggestions(suggestionsText.trim(), token);
      setSuggestions(result.suggestions);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to get suggestions');
    } finally {
      setIsLoadingSuggestions(false);
    }
  };

  const handleAddSuggestion = (term: string) => {
    setNewTerm(term);
    setNewPronunciation('');
    setActiveTab('dictionary');
  };

  // Filter rules by search query
  const filteredRules = rules.filter(
    (r) =>
      r.term.toLowerCase().includes(searchQuery.toLowerCase()) ||
      r.pronunciation.toLowerCase().includes(searchQuery.toLowerCase())
  );

  if (loadingState === 'loading') {
    return (
      <div className="max-w-4xl mx-auto">
        <h1 className="text-2xl font-bold text-gray-900 mb-8">
          Pronunciation Dictionary
        </h1>
        <div className="animate-pulse space-y-4">
          {[1, 2, 3].map((i) => (
            <div key={i} className="bg-gray-200 rounded-lg h-16" />
          ))}
        </div>
      </div>
    );
  }

  if (loadingState === 'error') {
    return (
      <div className="max-w-4xl mx-auto">
        <h1 className="text-2xl font-bold text-gray-900 mb-8">
          Pronunciation Dictionary
        </h1>
        <div className="bg-red-50 border border-red-200 rounded-lg p-6 text-center">
          <h3 className="text-lg font-medium text-red-800 mb-2">
            Failed to load dictionary
          </h3>
          <p className="text-red-600 mb-4">{error}</p>
          <button
            onClick={loadDictionary}
            className="bg-red-600 text-white px-4 py-2 rounded-md hover:bg-red-700"
          >
            Try Again
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-4xl mx-auto">
      <div className="flex items-center justify-between mb-8">
        <h1 className="text-2xl font-bold text-gray-900">
          Pronunciation Dictionary
        </h1>
        <span className="text-sm text-gray-500">
          {rules.length} rule{rules.length !== 1 ? 's' : ''}
        </span>
      </div>

      {error && (
        <div className="bg-red-50 border border-red-200 rounded-lg p-4 mb-6">
          <p className="text-red-600">{error}</p>
        </div>
      )}

      {/* Tabs */}
      <div className="border-b border-gray-200 mb-6">
        <nav className="flex gap-8">
          {(['dictionary', 'preview', 'suggestions'] as Tab[]).map((tab) => (
            <button
              key={tab}
              onClick={() => setActiveTab(tab)}
              className={`pb-4 text-sm font-medium border-b-2 transition-colors ${
                activeTab === tab
                  ? 'border-blue-600 text-blue-600'
                  : 'border-transparent text-gray-500 hover:text-gray-700'
              }`}
            >
              {tab === 'dictionary' && 'Dictionary'}
              {tab === 'preview' && 'Preview'}
              {tab === 'suggestions' && 'Suggestions'}
            </button>
          ))}
        </nav>
      </div>

      {/* Dictionary Tab */}
      {activeTab === 'dictionary' && (
        <div>
          {/* Add/Edit Form */}
          <div className="bg-white rounded-lg shadow-sm p-6 mb-6">
            <h2 className="text-lg font-semibold text-gray-900 mb-4">
              {editingTerm ? 'Edit Rule' : 'Add New Rule'}
            </h2>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Term
                </label>
                <input
                  type="text"
                  value={newTerm}
                  onChange={(e) => setNewTerm(e.target.value)}
                  placeholder="e.g., Kubernetes"
                  className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                  disabled={!!editingTerm}
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Pronunciation
                </label>
                <input
                  type="text"
                  value={newPronunciation}
                  onChange={(e) => setNewPronunciation(e.target.value)}
                  placeholder="e.g., koo-ber-net-eez"
                  className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                />
              </div>
            </div>
            <div className="flex gap-2">
              <button
                onClick={handleAddRule}
                disabled={!newTerm.trim() || !newPronunciation.trim() || isAdding}
                className="bg-blue-600 text-white px-4 py-2 rounded-lg hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {isAdding ? 'Saving...' : editingTerm ? 'Update Rule' : 'Add Rule'}
              </button>
              {editingTerm && (
                <button
                  onClick={() => {
                    setNewTerm('');
                    setNewPronunciation('');
                    setEditingTerm(null);
                  }}
                  className="text-gray-600 hover:text-gray-900 px-4 py-2"
                >
                  Cancel
                </button>
              )}
            </div>
          </div>

          {/* Search */}
          {rules.length > 5 && (
            <div className="mb-4">
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search rules..."
                className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent"
              />
            </div>
          )}

          {/* Rules List */}
          {filteredRules.length === 0 ? (
            <div className="bg-white rounded-lg shadow-sm p-8 text-center">
              <svg
                className="w-12 h-12 text-gray-300 mx-auto mb-4"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253"
                />
              </svg>
              <h3 className="text-gray-900 font-medium mb-2">
                {searchQuery ? 'No matching rules' : 'No pronunciation rules yet'}
              </h3>
              <p className="text-gray-500 text-sm">
                {searchQuery
                  ? 'Try a different search term'
                  : 'Add rules to customize how terms are pronounced in your audiobooks.'}
              </p>
            </div>
          ) : (
            <div className="bg-white rounded-lg shadow-sm divide-y divide-gray-100">
              {filteredRules.map((rule) => (
                <div
                  key={rule.term}
                  className="p-4 flex items-center justify-between hover:bg-gray-50"
                >
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-3">
                      <span className="font-medium text-gray-900">
                        {rule.term}
                      </span>
                      <svg
                        className="w-4 h-4 text-gray-400"
                        fill="none"
                        stroke="currentColor"
                        viewBox="0 0 24 24"
                      >
                        <path
                          strokeLinecap="round"
                          strokeLinejoin="round"
                          strokeWidth={2}
                          d="M14 5l7 7m0 0l-7 7m7-7H3"
                        />
                      </svg>
                      <span className="text-gray-600 italic">
                        {rule.pronunciation}
                      </span>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 ml-4">
                    {deleteConfirmTerm === rule.term ? (
                      <>
                        <span className="text-sm text-gray-600 mr-2">
                          Delete?
                        </span>
                        <button
                          onClick={() => handleDeleteRule(rule.term)}
                          disabled={isDeleting}
                          className="text-red-600 hover:text-red-700 text-sm font-medium"
                        >
                          {isDeleting ? 'Deleting...' : 'Yes'}
                        </button>
                        <button
                          onClick={() => setDeleteConfirmTerm(null)}
                          className="text-gray-600 hover:text-gray-700 text-sm"
                        >
                          No
                        </button>
                      </>
                    ) : (
                      <>
                        <button
                          onClick={() => handleEditRule(rule)}
                          className="text-gray-400 hover:text-blue-500 p-1"
                          title="Edit"
                        >
                          <svg
                            className="w-5 h-5"
                            fill="none"
                            stroke="currentColor"
                            viewBox="0 0 24 24"
                          >
                            <path
                              strokeLinecap="round"
                              strokeLinejoin="round"
                              strokeWidth={2}
                              d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z"
                            />
                          </svg>
                        </button>
                        <button
                          onClick={() => setDeleteConfirmTerm(rule.term)}
                          className="text-gray-400 hover:text-red-500 p-1"
                          title="Delete"
                        >
                          <svg
                            className="w-5 h-5"
                            fill="none"
                            stroke="currentColor"
                            viewBox="0 0 24 24"
                          >
                            <path
                              strokeLinecap="round"
                              strokeLinejoin="round"
                              strokeWidth={2}
                              d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"
                            />
                          </svg>
                        </button>
                      </>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Preview Tab */}
      {activeTab === 'preview' && (
        <div className="bg-white rounded-lg shadow-sm p-6">
          <h2 className="text-lg font-semibold text-gray-900 mb-4">
            Preview Pronunciation
          </h2>
          <p className="text-sm text-gray-500 mb-4">
            Enter text to see how your pronunciation rules will be applied.
          </p>

          <div className="mb-4">
            <textarea
              value={previewText}
              onChange={(e) => setPreviewText(e.target.value)}
              placeholder="Enter text to preview..."
              rows={4}
              className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent resize-none"
            />
          </div>

          <button
            onClick={handlePreview}
            disabled={!previewText.trim() || isPreviewing}
            className="bg-blue-600 text-white px-4 py-2 rounded-lg hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed mb-6"
          >
            {isPreviewing ? 'Processing...' : 'Preview'}
          </button>

          {previewResult && (
            <div className="space-y-4">
              {previewResult.changed ? (
                <>
                  <div>
                    <h3 className="text-sm font-medium text-gray-700 mb-2">
                      Original Text
                    </h3>
                    <div className="bg-gray-50 rounded-lg p-4 text-gray-600">
                      {previewResult.original}
                    </div>
                  </div>
                  <div>
                    <h3 className="text-sm font-medium text-gray-700 mb-2">
                      Modified Text
                    </h3>
                    <div className="bg-green-50 rounded-lg p-4 text-gray-900">
                      {previewResult.modified}
                    </div>
                  </div>
                  <div>
                    <h3 className="text-sm font-medium text-gray-700 mb-2">
                      Applied Rules ({previewResult.applied.length})
                    </h3>
                    <div className="flex flex-wrap gap-2">
                      {previewResult.applied.map((rule) => (
                        <span
                          key={rule.term}
                          className="bg-blue-100 text-blue-800 px-3 py-1 rounded-full text-sm"
                        >
                          {rule.term} → {rule.pronunciation}
                        </span>
                      ))}
                    </div>
                  </div>
                </>
              ) : (
                <div className="bg-gray-50 rounded-lg p-4 text-center">
                  <p className="text-gray-600">
                    No pronunciation rules were applied to this text.
                  </p>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Suggestions Tab */}
      {activeTab === 'suggestions' && (
        <div className="bg-white rounded-lg shadow-sm p-6">
          <h2 className="text-lg font-semibold text-gray-900 mb-4">
            Term Suggestions
          </h2>
          <p className="text-sm text-gray-500 mb-4">
            Paste text from your book to identify terms that might need
            pronunciation customization.
          </p>

          <div className="mb-4">
            <textarea
              value={suggestionsText}
              onChange={(e) => setSuggestionsText(e.target.value)}
              placeholder="Paste text from your book..."
              rows={4}
              className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent resize-none"
            />
          </div>

          <button
            onClick={handleGetSuggestions}
            disabled={!suggestionsText.trim() || isLoadingSuggestions}
            className="bg-blue-600 text-white px-4 py-2 rounded-lg hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed mb-6"
          >
            {isLoadingSuggestions ? 'Analyzing...' : 'Get Suggestions'}
          </button>

          {suggestions.length > 0 && (
            <div>
              <h3 className="text-sm font-medium text-gray-700 mb-3">
                Suggested Terms ({suggestions.length})
              </h3>
              <div className="space-y-2">
                {suggestions.map((suggestion) => (
                  <div
                    key={suggestion.term}
                    className="flex items-center justify-between bg-gray-50 rounded-lg p-3"
                  >
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 mb-1">
                        <span className="font-medium text-gray-900">
                          {suggestion.term}
                        </span>
                        <span className="text-xs bg-gray-200 text-gray-600 px-2 py-0.5 rounded">
                          {suggestion.category.replace('_', ' ')}
                        </span>
                        <span className="text-xs text-gray-500">
                          {suggestion.occurrences}x
                        </span>
                      </div>
                      <p className="text-sm text-gray-500 truncate">
                        {suggestion.context_sample}
                      </p>
                    </div>
                    <button
                      onClick={() => handleAddSuggestion(suggestion.term)}
                      className="ml-4 text-blue-600 hover:text-blue-700 text-sm font-medium"
                    >
                      Add Rule
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

          {suggestions.length === 0 && suggestionsText && !isLoadingSuggestions && (
            <div className="bg-gray-50 rounded-lg p-4 text-center">
              <p className="text-gray-600">
                No new terms found that need pronunciation rules.
              </p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
