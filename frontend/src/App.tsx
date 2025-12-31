import { useState } from 'react';
import { AuthModal, UserMenu } from './components/auth';
import { ConvertPage } from './components/upload';
import { JobStatusPage } from './components/jobs';
import { BookDetailPage } from './components/books';
import { LibraryPage } from './components/library';
import { BrowsePage } from './components/browse';
import { VoicesPage } from './components/voices';
import { PronunciationPage } from './components/pronunciation';
import { LandingPage } from './components/landing';
import { useAuth } from './contexts/AuthContext';

type Page = 'home' | 'convert' | 'job' | 'book' | 'library' | 'browse' | 'voices' | 'pronunciation';

function App() {
  const { user, loading } = useAuth();
  const [showAuthModal, setShowAuthModal] = useState(false);
  const [authMode, setAuthMode] = useState<'login' | 'register'>('login');
  const [currentPage, setCurrentPage] = useState<Page>('home');
  const [currentJobId, setCurrentJobId] = useState<string | null>(null);
  const [currentBookId, setCurrentBookId] = useState<string | null>(null);

  const openLogin = () => {
    setAuthMode('login');
    setShowAuthModal(true);
  };

  const openRegister = () => {
    setAuthMode('register');
    setShowAuthModal(true);
  };

  const navigateToJob = (jobId: string) => {
    setCurrentJobId(jobId);
    setCurrentPage('job');
  };

  const navigateToBook = (bookId: string) => {
    setCurrentBookId(bookId);
    setCurrentPage('book');
  };

  return (
    <div className="min-h-screen bg-gray-100">
      {/* Header */}
      <header className="bg-white shadow-sm">
        <div className="max-w-7xl mx-auto px-4 py-4 flex items-center justify-between">
          <div className="flex items-center gap-6">
            <h1 
              className="text-xl font-bold text-gray-900 cursor-pointer"
              onClick={() => setCurrentPage('home')}
            >
              PDF Audiobook Platform
            </h1>
            
            <nav className="flex items-center gap-4">
              <button
                onClick={() => setCurrentPage('home')}
                className={`text-sm font-medium ${
                  currentPage === 'home' 
                    ? 'text-blue-600' 
                    : 'text-gray-600 hover:text-gray-900'
                }`}
              >
                Home
              </button>
              <button
                onClick={() => setCurrentPage('browse')}
                className={`text-sm font-medium ${
                  currentPage === 'browse' 
                    ? 'text-blue-600' 
                    : 'text-gray-600 hover:text-gray-900'
                }`}
              >
                Browse
              </button>
              {user && (
                <>
                  <button
                    onClick={() => setCurrentPage('library')}
                    className={`text-sm font-medium ${
                      currentPage === 'library' 
                        ? 'text-blue-600' 
                        : 'text-gray-600 hover:text-gray-900'
                    }`}
                  >
                    My Library
                  </button>
                  <button
                    onClick={() => setCurrentPage('voices')}
                    className={`text-sm font-medium ${
                      currentPage === 'voices' 
                        ? 'text-blue-600' 
                        : 'text-gray-600 hover:text-gray-900'
                    }`}
                  >
                    Voices
                  </button>
                  <button
                    onClick={() => setCurrentPage('pronunciation')}
                    className={`text-sm font-medium ${
                      currentPage === 'pronunciation' 
                        ? 'text-blue-600' 
                        : 'text-gray-600 hover:text-gray-900'
                    }`}
                  >
                    Pronunciation
                  </button>
                  <button
                    onClick={() => setCurrentPage('convert')}
                    className={`text-sm font-medium ${
                      currentPage === 'convert' 
                        ? 'text-blue-600' 
                        : 'text-gray-600 hover:text-gray-900'
                    }`}
                  >
                    Convert PDF
                  </button>
                </>
              )}
            </nav>
          </div>
          
          <div className="flex items-center gap-4">
            {loading ? (
              <div className="h-8 w-8 animate-pulse bg-gray-200 rounded-full" />
            ) : user ? (
              <UserMenu />
            ) : (
              <>
                <button
                  onClick={openLogin}
                  className="text-sm font-medium text-gray-700 hover:text-gray-900"
                >
                  Sign In
                </button>
                <button
                  onClick={openRegister}
                  className="text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 px-4 py-2 rounded-md"
                >
                  Get Started
                </button>
              </>
            )}
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="py-12 px-4">
        {currentPage === 'home' && (
          <LandingPage
            onConvert={() => setCurrentPage('convert')}
            onViewBook={navigateToBook}
            onSignIn={openLogin}
          />
        )}
        
        {currentPage === 'convert' && (
          <ConvertPage onJobCreated={navigateToJob} />
        )}
        
        {currentPage === 'job' && currentJobId && (
          <JobStatusPage 
            jobId={currentJobId} 
            onBack={() => setCurrentPage('home')}
            onViewBook={navigateToBook}
          />
        )}
        
        {currentPage === 'book' && currentBookId && (
          <BookDetailPage
            bookId={currentBookId}
            onBack={() => setCurrentPage('library')}
          />
        )}
        
        {currentPage === 'library' && (
          <LibraryPage
            onViewBook={navigateToBook}
            onConvert={() => setCurrentPage('convert')}
          />
        )}
        
        {currentPage === 'browse' && (
          <BrowsePage
            onViewBook={navigateToBook}
            onSignIn={openLogin}
          />
        )}
        
        {currentPage === 'voices' && (
          <VoicesPage />
        )}
        
        {currentPage === 'pronunciation' && (
          <PronunciationPage />
        )}
      </main>

      {/* Auth Modal */}
      <AuthModal
        isOpen={showAuthModal}
        onClose={() => setShowAuthModal(false)}
        initialMode={authMode}
      />
    </div>
  );
}

export default App;
