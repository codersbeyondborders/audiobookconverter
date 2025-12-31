import { useState, useEffect } from 'react';
import { TTSPreviewWidget } from '../tts';
import { getPublicBooks, type PublicBookResponse } from '../../api/books';
import { useAuth } from '../../contexts/AuthContext';

interface LandingPageProps {
  onConvert: () => void;
  onViewBook: (bookId: string) => void;
  onSignIn: () => void;
}

export function LandingPage({ onConvert, onViewBook, onSignIn }: LandingPageProps) {
  const { user } = useAuth();
  const [featuredBooks, setFeaturedBooks] = useState<PublicBookResponse[]>([]);
  const [loadingBooks, setLoadingBooks] = useState(true);

  useEffect(() => {
    async function loadFeaturedBooks() {
      try {
        // Get ready books for featured section
        const books = await getPublicBooks('READY', 8);
        setFeaturedBooks(books);
      } catch (err) {
        console.error('Failed to load featured books:', err);
      } finally {
        setLoadingBooks(false);
      }
    }
    loadFeaturedBooks();
  }, []);

  const formatDate = (dateStr: string) => {
    const date = new Date(dateStr);
    return date.toLocaleDateString('en-US', {
      month: 'short',
      day: 'numeric',
    });
  };

  return (
    <div className="space-y-16">
      {/* Hero Section */}
      <section className="text-center max-w-4xl mx-auto">
        <h1 className="text-5xl font-bold text-gray-900 mb-6">
          Transform Your PDFs into
          <span className="text-blue-600"> Audiobooks</span>
        </h1>
        <p className="text-xl text-gray-600 mb-8 max-w-2xl mx-auto">
          Convert any PDF document into a high-quality audiobook using AI-powered 
          text-to-speech. Listen to your books, papers, and documents anywhere.
        </p>
        
        {/* CTA Buttons */}
        <div className="flex items-center justify-center gap-4 mb-12">
          {user ? (
            <button
              onClick={onConvert}
              className="bg-blue-600 text-white px-8 py-3 rounded-lg font-semibold text-lg hover:bg-blue-700 transition-colors shadow-lg hover:shadow-xl"
            >
              Upload PDF to Convert
            </button>
          ) : (
            <>
              <button
                onClick={onSignIn}
                className="bg-blue-600 text-white px-8 py-3 rounded-lg font-semibold text-lg hover:bg-blue-700 transition-colors shadow-lg hover:shadow-xl"
              >
                Get Started Free
              </button>
              <button
                onClick={() => document.getElementById('tts-preview')?.scrollIntoView({ behavior: 'smooth' })}
                className="bg-white text-gray-700 px-8 py-3 rounded-lg font-semibold text-lg border border-gray-300 hover:bg-gray-50 transition-colors"
              >
                Try Voice Preview
              </button>
            </>
          )}
        </div>

        {/* Feature highlights */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-8 text-left">
          <div className="bg-white rounded-xl p-6 shadow-sm">
            <div className="w-12 h-12 bg-blue-100 rounded-lg flex items-center justify-center mb-4">
              <svg className="w-6 h-6 text-blue-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
              </svg>
            </div>
            <h3 className="text-lg font-semibold text-gray-900 mb-2">Smart PDF Processing</h3>
            <p className="text-gray-600">
              Automatically extracts text from digital and scanned PDFs with intelligent OCR.
            </p>
          </div>

          <div className="bg-white rounded-xl p-6 shadow-sm">
            <div className="w-12 h-12 bg-green-100 rounded-lg flex items-center justify-center mb-4">
              <svg className="w-6 h-6 text-green-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 11a7 7 0 01-7 7m0 0a7 7 0 01-7-7m7 7v4m0 0H8m4 0h4m-4-8a3 3 0 01-3-3V5a3 3 0 116 0v6a3 3 0 01-3 3z" />
              </svg>
            </div>
            <h3 className="text-lg font-semibold text-gray-900 mb-2">Natural Voices</h3>
            <p className="text-gray-600">
              Choose from premium AI voices or clone your own for personalized narration.
            </p>
          </div>

          <div className="bg-white rounded-xl p-6 shadow-sm">
            <div className="w-12 h-12 bg-purple-100 rounded-lg flex items-center justify-center mb-4">
              <svg className="w-6 h-6 text-purple-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253" />
              </svg>
            </div>
            <h3 className="text-lg font-semibold text-gray-900 mb-2">Chapter Navigation</h3>
            <p className="text-gray-600">
              AI-powered chapter detection for easy navigation and bookmarking.
            </p>
          </div>
        </div>
      </section>

      {/* TTS Preview Section */}
      <section id="tts-preview" className="max-w-4xl mx-auto">
        <div className="text-center mb-8">
          <h2 className="text-3xl font-bold text-gray-900 mb-4">
            Try Our Voice Preview
          </h2>
          <p className="text-gray-600">
            Enter any text below to hear how it sounds with our AI voices
          </p>
        </div>
        <TTSPreviewWidget />
      </section>

      {/* Featured Audiobooks Section */}
      {(featuredBooks.length > 0 || loadingBooks) && (
        <section className="max-w-6xl mx-auto">
          <div className="flex items-center justify-between mb-8">
            <div>
              <h2 className="text-3xl font-bold text-gray-900 mb-2">
                Featured Audiobooks
              </h2>
              <p className="text-gray-600">
                Discover audiobooks created by our community
              </p>
            </div>
          </div>

          {loadingBooks ? (
            <div className="grid grid-cols-2 md:grid-cols-4 gap-6">
              {[1, 2, 3, 4].map((i) => (
                <div key={i} className="animate-pulse">
                  <div className="bg-gray-200 rounded-lg h-40 mb-3" />
                  <div className="h-4 bg-gray-200 rounded w-3/4 mb-2" />
                  <div className="h-3 bg-gray-200 rounded w-1/2" />
                </div>
              ))}
            </div>
          ) : (
            <div className="grid grid-cols-2 md:grid-cols-4 gap-6">
              {featuredBooks.map((book) => (
                <FeaturedBookCard
                  key={book.id}
                  book={book}
                  isAuthenticated={!!user}
                  onViewBook={onViewBook}
                  onSignIn={onSignIn}
                  formatDate={formatDate}
                />
              ))}
            </div>
          )}
        </section>
      )}

      {/* How It Works Section */}
      <section className="max-w-4xl mx-auto">
        <div className="text-center mb-12">
          <h2 className="text-3xl font-bold text-gray-900 mb-4">
            How It Works
          </h2>
          <p className="text-gray-600">
            Convert your PDF to audiobook in three simple steps
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
          <div className="text-center">
            <div className="w-16 h-16 bg-blue-600 text-white rounded-full flex items-center justify-center text-2xl font-bold mx-auto mb-4">
              1
            </div>
            <h3 className="text-lg font-semibold text-gray-900 mb-2">Upload Your PDF</h3>
            <p className="text-gray-600">
              Upload any PDF document - books, papers, articles, or reports.
            </p>
          </div>

          <div className="text-center">
            <div className="w-16 h-16 bg-blue-600 text-white rounded-full flex items-center justify-center text-2xl font-bold mx-auto mb-4">
              2
            </div>
            <h3 className="text-lg font-semibold text-gray-900 mb-2">Choose Your Voice</h3>
            <p className="text-gray-600">
              Select from premium AI voices or use your own cloned voice.
            </p>
          </div>

          <div className="text-center">
            <div className="w-16 h-16 bg-blue-600 text-white rounded-full flex items-center justify-center text-2xl font-bold mx-auto mb-4">
              3
            </div>
            <h3 className="text-lg font-semibold text-gray-900 mb-2">Listen Anywhere</h3>
            <p className="text-gray-600">
              Stream your audiobook with chapter navigation and playback controls.
            </p>
          </div>
        </div>

        {!user && (
          <div className="text-center mt-12">
            <button
              onClick={onSignIn}
              className="bg-blue-600 text-white px-8 py-3 rounded-lg font-semibold text-lg hover:bg-blue-700 transition-colors"
            >
              Start Converting Now
            </button>
          </div>
        )}
      </section>
    </div>
  );
}

interface FeaturedBookCardProps {
  book: PublicBookResponse;
  isAuthenticated: boolean;
  onViewBook: (bookId: string) => void;
  onSignIn: () => void;
  formatDate: (dateStr: string) => string;
}

function FeaturedBookCard({ 
  book, 
  isAuthenticated, 
  onViewBook, 
  onSignIn,
  formatDate 
}: FeaturedBookCardProps) {
  const handleClick = () => {
    if (isAuthenticated) {
      onViewBook(book.id);
    } else {
      onSignIn();
    }
  };

  return (
    <div
      onClick={handleClick}
      className="bg-white rounded-lg shadow-sm overflow-hidden cursor-pointer group hover:shadow-md transition-shadow"
    >
      {/* Book cover */}
      <div className="relative h-40 bg-gradient-to-br from-blue-500 to-purple-600 flex items-center justify-center">
        {book.cover_url ? (
          <img
            src={book.cover_url}
            alt={book.title}
            className="w-full h-full object-cover"
          />
        ) : (
          <svg className="w-12 h-12 text-white/50" fill="currentColor" viewBox="0 0 24 24">
            <path d="M18 2H6c-1.1 0-2 .9-2 2v16c0 1.1.9 2 2 2h12c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2zM6 4h5v8l-2.5-1.5L6 12V4z" />
          </svg>
        )}

        {/* Play overlay */}
        <div className="absolute inset-0 bg-black/0 group-hover:bg-black/30 flex items-center justify-center transition-colors">
          {isAuthenticated ? (
            <svg className="w-10 h-10 text-white opacity-0 group-hover:opacity-100 transition-opacity" fill="currentColor" viewBox="0 0 24 24">
              <path d="M8 5v14l11-7z" />
            </svg>
          ) : (
            <div className="opacity-0 group-hover:opacity-100 transition-opacity flex flex-col items-center">
              <svg className="w-8 h-8 text-white mb-1" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
              </svg>
              <span className="text-white text-xs font-medium">Sign in to play</span>
            </div>
          )}
        </div>
      </div>

      {/* Book info */}
      <div className="p-4">
        <h3 className="font-medium text-gray-900 truncate mb-1">
          {book.title}
        </h3>
        {book.author && (
          <p className="text-sm text-gray-500 truncate mb-1">
            {book.author}
          </p>
        )}
        <p className="text-xs text-gray-400">
          {formatDate(book.created_at)}
        </p>
      </div>
    </div>
  );
}
