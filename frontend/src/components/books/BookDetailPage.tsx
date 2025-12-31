import { useState, useEffect } from 'react';
import type { BookResponse } from '../../api/books';
import { getBook } from '../../api/books';
import type { ChapterResponse } from '../../api/chapters';
import { getChapters } from '../../api/chapters';
import { AudioPlayer } from '../player';
import { useAuth } from '../../contexts/AuthContext';

interface BookDetailPageProps {
  bookId: string;
  onBack: () => void;
}

type LoadingState = 'loading' | 'loaded' | 'error';

export function BookDetailPage({ bookId, onBack }: BookDetailPageProps) {
  const { user } = useAuth();
  const [book, setBook] = useState<BookResponse | null>(null);
  const [chapters, setChapters] = useState<ChapterResponse[]>([]);
  const [loadingState, setLoadingState] = useState<LoadingState>('loading');
  const [error, setError] = useState<string | null>(null);
  const [currentChapterIndex, setCurrentChapterIndex] = useState(0);
  const [retryCount, setRetryCount] = useState(0);

  useEffect(() => {
    let cancelled = false;

    async function loadBookData() {
      if (!user) return;

      setLoadingState('loading');
      setError(null);

      try {
        const token = await user.getIdToken();
        
        // Load book and chapters in parallel
        const [bookData, chaptersData] = await Promise.all([
          getBook(bookId, token),
          getChapters(bookId, token),
        ]);

        if (!cancelled) {
          setBook(bookData);
          setChapters(chaptersData);
          setLoadingState('loaded');
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Failed to load book');
          setLoadingState('error');
        }
      }
    }

    loadBookData();

    return () => {
      cancelled = true;
    };
  }, [bookId, user, retryCount]);

  const handleRetry = () => {
    setRetryCount((c) => c + 1);
  };

  // Calculate total duration
  const totalDuration = chapters.reduce(
    (sum, ch) => sum + (ch.duration || 0),
    0
  );

  // Calculate playback progress
  const completedChapters = chapters.filter((ch) => ch.audio_path).length;
  const progressPercent = chapters.length > 0 
    ? Math.round((completedChapters / chapters.length) * 100) 
    : 0;

  // Format duration as HH:MM:SS or MM:SS
  const formatDuration = (seconds: number): string => {
    if (!isFinite(seconds) || seconds < 0) return '0:00';
    const h = Math.floor(seconds / 3600);
    const m = Math.floor((seconds % 3600) / 60);
    const s = Math.floor(seconds % 60);
    if (h > 0) {
      return `${h}h ${m}m`;
    }
    return `${m}m ${s}s`;
  };

  // Get status badge color
  const getStatusColor = (status: string) => {
    switch (status) {
      case 'READY':
        return 'bg-green-100 text-green-800';
      case 'PROCESSING':
        return 'bg-blue-100 text-blue-800';
      case 'FAILED':
        return 'bg-red-100 text-red-800';
      default:
        return 'bg-gray-100 text-gray-800';
    }
  };

  if (loadingState === 'loading') {
    return (
      <div className="max-w-4xl mx-auto">
        <div className="animate-pulse">
          <div className="h-8 bg-gray-200 rounded w-1/4 mb-4" />
          <div className="h-64 bg-gray-200 rounded mb-4" />
          <div className="h-32 bg-gray-200 rounded" />
        </div>
      </div>
    );
  }

  if (loadingState === 'error' || !book) {
    return (
      <div className="max-w-4xl mx-auto">
        <button
          onClick={onBack}
          className="flex items-center gap-2 text-gray-600 hover:text-gray-900 mb-6"
        >
          <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
          </svg>
          Back
        </button>
        
        <div className="bg-red-50 border border-red-200 rounded-lg p-6 text-center">
          <svg className="w-12 h-12 text-red-400 mx-auto mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
          </svg>
          <h3 className="text-lg font-medium text-red-800 mb-2">
            Failed to load book
          </h3>
          <p className="text-red-600 mb-4">{error}</p>
          <button
            onClick={handleRetry}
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
      {/* Back button */}
      <button
        onClick={onBack}
        className="flex items-center gap-2 text-gray-600 hover:text-gray-900 mb-6"
      >
        <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
        </svg>
        Back to Library
      </button>

      {/* Book header */}
      <div className="bg-white rounded-lg shadow-sm p-6 mb-6">
        <div className="flex gap-6">
          {/* Book cover placeholder */}
          <div className="w-32 h-44 bg-gradient-to-br from-blue-500 to-purple-600 rounded-lg flex items-center justify-center flex-shrink-0">
            {book.cover_url ? (
              <img
                src={book.cover_url}
                alt={book.title}
                className="w-full h-full object-cover rounded-lg"
              />
            ) : (
              <svg className="w-12 h-12 text-white/50" fill="currentColor" viewBox="0 0 24 24">
                <path d="M18 2H6c-1.1 0-2 .9-2 2v16c0 1.1.9 2 2 2h12c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2zM6 4h5v8l-2.5-1.5L6 12V4z" />
              </svg>
            )}
          </div>

          {/* Book info */}
          <div className="flex-1">
            <div className="flex items-start justify-between">
              <div>
                <h1 className="text-2xl font-bold text-gray-900 mb-1">
                  {book.title}
                </h1>
                {book.author && (
                  <p className="text-gray-600 mb-3">by {book.author}</p>
                )}
              </div>
              <span className={`px-3 py-1 rounded-full text-sm font-medium ${getStatusColor(book.status)}`}>
                {book.status}
              </span>
            </div>

            {/* Book stats */}
            <div className="flex gap-6 text-sm text-gray-500 mt-4">
              <div className="flex items-center gap-1">
                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                </svg>
                {chapters.length} chapters
              </div>
              {totalDuration > 0 && (
                <div className="flex items-center gap-1">
                  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
                  </svg>
                  {formatDuration(totalDuration)}
                </div>
              )}
              <div className="flex items-center gap-1">
                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 19V6l12-3v13M9 19c0 1.105-1.343 2-3 2s-3-.895-3-2 1.343-2 3-2 3 .895 3 2zm12-3c0 1.105-1.343 2-3 2s-3-.895-3-2 1.343-2 3-2 3 .895 3 2zM9 10l12-3" />
                </svg>
                {progressPercent}% audio ready
              </div>
            </div>

            {/* Progress bar */}
            {chapters.length > 0 && (
              <div className="mt-4">
                <div className="h-2 bg-gray-200 rounded-full overflow-hidden">
                  <div
                    className="h-full bg-green-500 transition-all duration-300"
                    style={{ width: `${progressPercent}%` }}
                  />
                </div>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Audio player */}
      {book.status === 'READY' && chapters.length > 0 ? (
        <div className="mb-6">
          <AudioPlayer
            chapters={chapters}
            bookId={bookId}
            initialChapterIndex={currentChapterIndex}
            onChapterChange={setCurrentChapterIndex}
          />
        </div>
      ) : book.status === 'PROCESSING' ? (
        <div className="bg-blue-50 border border-blue-200 rounded-lg p-6 text-center mb-6">
          <svg className="w-12 h-12 text-blue-400 mx-auto mb-4 animate-spin" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
          </svg>
          <h3 className="text-lg font-medium text-blue-800 mb-2">
            Conversion in Progress
          </h3>
          <p className="text-blue-600">
            Your audiobook is being generated. This may take a few minutes.
          </p>
        </div>
      ) : book.status === 'FAILED' ? (
        <div className="bg-red-50 border border-red-200 rounded-lg p-6 text-center mb-6">
          <svg className="w-12 h-12 text-red-400 mx-auto mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
          </svg>
          <h3 className="text-lg font-medium text-red-800 mb-2">
            Conversion Failed
          </h3>
          <p className="text-red-600">
            There was an error converting your book. Please try again.
          </p>
        </div>
      ) : chapters.length === 0 ? (
        <div className="bg-gray-50 border border-gray-200 rounded-lg p-6 text-center mb-6">
          <svg className="w-12 h-12 text-gray-400 mx-auto mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
          </svg>
          <h3 className="text-lg font-medium text-gray-800 mb-2">
            No Chapters Yet
          </h3>
          <p className="text-gray-600">
            This book hasn't been processed yet.
          </p>
        </div>
      ) : null}

      {/* Chapter list (when not in player) */}
      {chapters.length > 0 && book.status !== 'READY' && (
        <div className="bg-white rounded-lg shadow-sm overflow-hidden">
          <div className="p-4 border-b border-gray-200">
            <h2 className="text-lg font-medium text-gray-900">Chapters</h2>
          </div>
          <div className="divide-y divide-gray-100">
            {chapters.map((chapter, index) => (
              <div
                key={chapter.id}
                className="px-4 py-3 flex items-center gap-4"
              >
                <span className="text-sm text-gray-400 w-8">
                  {index + 1}
                </span>
                <div className="flex-1">
                  <p className="text-sm font-medium text-gray-900">
                    {chapter.title}
                  </p>
                  <p className="text-xs text-gray-500">
                    Pages {chapter.start_page} - {chapter.end_page}
                  </p>
                </div>
                {chapter.duration && (
                  <span className="text-sm text-gray-500">
                    {formatDuration(chapter.duration)}
                  </span>
                )}
                {chapter.audio_path ? (
                  <span className="text-xs text-green-600 bg-green-50 px-2 py-1 rounded">
                    Ready
                  </span>
                ) : (
                  <span className="text-xs text-gray-400 bg-gray-50 px-2 py-1 rounded">
                    Pending
                  </span>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
