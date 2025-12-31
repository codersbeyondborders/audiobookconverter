import { useState, useRef, useEffect, useCallback } from 'react';
import type { ChapterResponse } from '../../api/chapters';
import { getChapterAudioUrl } from '../../api/chapters';
import { useAuth } from '../../contexts/AuthContext';

interface AudioPlayerProps {
  chapters: ChapterResponse[];
  bookId: string;
  initialChapterIndex?: number;
  onChapterChange?: (chapterIndex: number) => void;
}

interface PlaybackState {
  isPlaying: boolean;
  currentTime: number;
  duration: number;
  buffered: number;
}

const STORAGE_KEY_PREFIX = 'audiobook_progress_';

export function AudioPlayer({
  chapters,
  bookId,
  initialChapterIndex = 0,
  onChapterChange,
}: AudioPlayerProps) {
  const { user } = useAuth();
  const audioRef = useRef<HTMLAudioElement>(null);
  const [currentChapterIndex, setCurrentChapterIndex] = useState(initialChapterIndex);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [playbackState, setPlaybackState] = useState<PlaybackState>({
    isPlaying: false,
    currentTime: 0,
    duration: 0,
    buffered: 0,
  });

  const currentChapter = chapters[currentChapterIndex];
  const storageKey = `${STORAGE_KEY_PREFIX}${bookId}`;

  // Load saved progress from localStorage
  const loadSavedProgress = useCallback(() => {
    try {
      const saved = localStorage.getItem(storageKey);
      if (saved) {
        const { chapterIndex, time } = JSON.parse(saved);
        if (chapterIndex !== undefined && chapterIndex < chapters.length) {
          setCurrentChapterIndex(chapterIndex);
          return { chapterIndex, time };
        }
      }
    } catch {
      // Ignore parse errors
    }
    return null;
  }, [storageKey, chapters.length]);

  // Save progress to localStorage
  const saveProgress = useCallback(() => {
    if (audioRef.current) {
      const progress = {
        chapterIndex: currentChapterIndex,
        time: audioRef.current.currentTime,
      };
      localStorage.setItem(storageKey, JSON.stringify(progress));
    }
  }, [currentChapterIndex, storageKey]);

  // Load audio URL for current chapter
  const loadChapterAudio = useCallback(async () => {
    if (!currentChapter || !user) return;
    
    // Check if chapter has audio
    if (!currentChapter.audio_path) {
      setError('Audio not available for this chapter');
      setAudioUrl(null);
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const token = await user.getIdToken();
      const response = await getChapterAudioUrl(
        currentChapter.id,
        bookId,
        token
      );
      setAudioUrl(response.url);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load audio');
      setAudioUrl(null);
    } finally {
      setLoading(false);
    }
  }, [currentChapter, bookId, user]);

  // Load audio when chapter changes
  useEffect(() => {
    loadChapterAudio();
    onChapterChange?.(currentChapterIndex);
  }, [currentChapterIndex, loadChapterAudio, onChapterChange]);

  // Load saved progress on mount
  useEffect(() => {
    const saved = loadSavedProgress();
    if (saved && audioRef.current) {
      // Will be applied when audio loads
    }
  }, [loadSavedProgress]);

  // Save progress periodically
  useEffect(() => {
    const interval = setInterval(saveProgress, 5000);
    return () => clearInterval(interval);
  }, [saveProgress]);

  // Audio event handlers
  const handleTimeUpdate = () => {
    if (audioRef.current) {
      setPlaybackState((prev) => ({
        ...prev,
        currentTime: audioRef.current!.currentTime,
      }));
    }
  };

  const handleLoadedMetadata = () => {
    if (audioRef.current) {
      setPlaybackState((prev) => ({
        ...prev,
        duration: audioRef.current!.duration,
      }));

      // Restore saved position if this is the initial load
      const saved = localStorage.getItem(storageKey);
      if (saved) {
        try {
          const { chapterIndex, time } = JSON.parse(saved);
          if (chapterIndex === currentChapterIndex && time > 0) {
            audioRef.current.currentTime = time;
          }
        } catch {
          // Ignore
        }
      }
    }
  };

  const handleProgress = () => {
    if (audioRef.current && audioRef.current.buffered.length > 0) {
      const buffered = audioRef.current.buffered.end(
        audioRef.current.buffered.length - 1
      );
      setPlaybackState((prev) => ({
        ...prev,
        buffered,
      }));
    }
  };

  const handleEnded = () => {
    setPlaybackState((prev) => ({ ...prev, isPlaying: false }));
    // Auto-advance to next chapter
    if (currentChapterIndex < chapters.length - 1) {
      setCurrentChapterIndex(currentChapterIndex + 1);
    }
  };

  const handlePlay = () => {
    setPlaybackState((prev) => ({ ...prev, isPlaying: true }));
  };

  const handlePause = () => {
    setPlaybackState((prev) => ({ ...prev, isPlaying: false }));
    saveProgress();
  };

  // Playback controls
  const togglePlayPause = () => {
    if (audioRef.current) {
      if (playbackState.isPlaying) {
        audioRef.current.pause();
      } else {
        audioRef.current.play();
      }
    }
  };

  const seek = (time: number) => {
    if (audioRef.current) {
      audioRef.current.currentTime = Math.max(
        0,
        Math.min(time, playbackState.duration)
      );
    }
  };

  const seekRelative = (delta: number) => {
    if (audioRef.current) {
      seek(audioRef.current.currentTime + delta);
    }
  };

  const goToChapter = (index: number) => {
    if (index >= 0 && index < chapters.length) {
      saveProgress();
      setCurrentChapterIndex(index);
    }
  };

  const previousChapter = () => {
    if (currentChapterIndex > 0) {
      goToChapter(currentChapterIndex - 1);
    }
  };

  const nextChapter = () => {
    if (currentChapterIndex < chapters.length - 1) {
      goToChapter(currentChapterIndex + 1);
    }
  };

  // Format time as MM:SS or HH:MM:SS
  const formatTime = (seconds: number): string => {
    if (!isFinite(seconds) || seconds < 0) return '0:00';
    const h = Math.floor(seconds / 3600);
    const m = Math.floor((seconds % 3600) / 60);
    const s = Math.floor(seconds % 60);
    if (h > 0) {
      return `${h}:${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`;
    }
    return `${m}:${s.toString().padStart(2, '0')}`;
  };

  // Progress bar click handler
  const handleProgressBarClick = (e: React.MouseEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const percent = (e.clientX - rect.left) / rect.width;
    seek(percent * playbackState.duration);
  };

  if (chapters.length === 0) {
    return (
      <div className="bg-gray-800 text-white p-4 rounded-lg">
        <p className="text-center text-gray-400">No chapters available</p>
      </div>
    );
  }

  return (
    <div className="bg-gray-800 text-white rounded-lg overflow-hidden">
      {/* Hidden audio element */}
      <audio
        ref={audioRef}
        src={audioUrl || undefined}
        onTimeUpdate={handleTimeUpdate}
        onLoadedMetadata={handleLoadedMetadata}
        onProgress={handleProgress}
        onEnded={handleEnded}
        onPlay={handlePlay}
        onPause={handlePause}
      />

      {/* Current chapter info */}
      <div className="p-4 border-b border-gray-700">
        <p className="text-sm text-gray-400">
          Chapter {currentChapterIndex + 1} of {chapters.length}
        </p>
        <h3 className="text-lg font-medium truncate">
          {currentChapter?.title || 'Unknown Chapter'}
        </h3>
      </div>

      {/* Error state */}
      {error && (
        <div className="px-4 py-2 bg-red-900/50 text-red-200 text-sm">
          {error}
        </div>
      )}

      {/* Loading state */}
      {loading && (
        <div className="px-4 py-2 bg-blue-900/50 text-blue-200 text-sm">
          Loading audio...
        </div>
      )}

      {/* Progress bar */}
      <div className="px-4 pt-4">
        <div
          className="h-2 bg-gray-700 rounded-full cursor-pointer relative"
          onClick={handleProgressBarClick}
        >
          {/* Buffered progress */}
          <div
            className="absolute h-full bg-gray-600 rounded-full"
            style={{
              width: `${(playbackState.buffered / playbackState.duration) * 100 || 0}%`,
            }}
          />
          {/* Playback progress */}
          <div
            className="absolute h-full bg-blue-500 rounded-full"
            style={{
              width: `${(playbackState.currentTime / playbackState.duration) * 100 || 0}%`,
            }}
          />
        </div>
        <div className="flex justify-between text-xs text-gray-400 mt-1">
          <span>{formatTime(playbackState.currentTime)}</span>
          <span>{formatTime(playbackState.duration)}</span>
        </div>
      </div>

      {/* Playback controls */}
      <div className="p-4 flex items-center justify-center gap-4">
        {/* Previous chapter */}
        <button
          onClick={previousChapter}
          disabled={currentChapterIndex === 0}
          className="p-2 text-gray-400 hover:text-white disabled:opacity-50 disabled:cursor-not-allowed"
          title="Previous chapter"
        >
          <svg className="w-6 h-6" fill="currentColor" viewBox="0 0 24 24">
            <path d="M6 6h2v12H6zm3.5 6l8.5 6V6z" />
          </svg>
        </button>

        {/* Rewind 10s */}
        <button
          onClick={() => seekRelative(-10)}
          className="p-2 text-gray-400 hover:text-white"
          title="Rewind 10 seconds"
        >
          <svg className="w-6 h-6" fill="currentColor" viewBox="0 0 24 24">
            <path d="M12 5V1L7 6l5 5V7c3.31 0 6 2.69 6 6s-2.69 6-6 6-6-2.69-6-6H4c0 4.42 3.58 8 8 8s8-3.58 8-8-3.58-8-8-8z" />
            <text x="9" y="15" fontSize="6" fill="currentColor">10</text>
          </svg>
        </button>

        {/* Play/Pause */}
        <button
          onClick={togglePlayPause}
          disabled={loading || !audioUrl}
          className="p-4 bg-blue-600 rounded-full hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed"
          title={playbackState.isPlaying ? 'Pause' : 'Play'}
        >
          {playbackState.isPlaying ? (
            <svg className="w-8 h-8" fill="currentColor" viewBox="0 0 24 24">
              <path d="M6 19h4V5H6v14zm8-14v14h4V5h-4z" />
            </svg>
          ) : (
            <svg className="w-8 h-8" fill="currentColor" viewBox="0 0 24 24">
              <path d="M8 5v14l11-7z" />
            </svg>
          )}
        </button>

        {/* Forward 30s */}
        <button
          onClick={() => seekRelative(30)}
          className="p-2 text-gray-400 hover:text-white"
          title="Forward 30 seconds"
        >
          <svg className="w-6 h-6" fill="currentColor" viewBox="0 0 24 24">
            <path d="M12 5V1l5 5-5 5V7c-3.31 0-6 2.69-6 6s2.69 6 6 6 6-2.69 6-6h2c0 4.42-3.58 8-8 8s-8-3.58-8-8 3.58-8 8-8z" />
            <text x="9" y="15" fontSize="6" fill="currentColor">30</text>
          </svg>
        </button>

        {/* Next chapter */}
        <button
          onClick={nextChapter}
          disabled={currentChapterIndex === chapters.length - 1}
          className="p-2 text-gray-400 hover:text-white disabled:opacity-50 disabled:cursor-not-allowed"
          title="Next chapter"
        >
          <svg className="w-6 h-6" fill="currentColor" viewBox="0 0 24 24">
            <path d="M6 18l8.5-6L6 6v12zM16 6v12h2V6h-2z" />
          </svg>
        </button>
      </div>

      {/* Chapter list */}
      <div className="border-t border-gray-700">
        <div className="p-3 bg-gray-900/50">
          <h4 className="text-sm font-medium text-gray-400">Chapters</h4>
        </div>
        <div className="max-h-48 overflow-y-auto">
          {chapters.map((chapter, index) => (
            <button
              key={chapter.id}
              onClick={() => goToChapter(index)}
              className={`w-full px-4 py-2 text-left flex items-center gap-3 hover:bg-gray-700/50 ${
                index === currentChapterIndex ? 'bg-gray-700' : ''
              }`}
            >
              <span className="text-sm text-gray-500 w-6">
                {index + 1}
              </span>
              <span className="flex-1 truncate text-sm">
                {chapter.title}
              </span>
              {chapter.duration && (
                <span className="text-xs text-gray-500">
                  {formatTime(chapter.duration)}
                </span>
              )}
              {!chapter.audio_path && (
                <span className="text-xs text-yellow-500">
                  No audio
                </span>
              )}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
