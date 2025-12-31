import { useState, useEffect, useRef } from 'react';
import { generateTTSPreview, fetchDemoVoices, type DemoVoice, type TTSSettings } from '../../api/tts';
import { TTS_PREVIEW_CHAR_LIMIT } from '../../../../shared/src/constants';

const DEFAULT_SETTINGS: TTSSettings = {
  stability: 0.5,
  similarity_boost: 0.75,
  style: 0,
};

export function TTSPreviewWidget() {
  const [text, setText] = useState('');
  const [voices, setVoices] = useState<DemoVoice[]>([]);
  const [selectedVoiceId, setSelectedVoiceId] = useState('');
  const [settings, setSettings] = useState<TTSSettings>(DEFAULT_SETTINGS);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const audioRef = useRef<HTMLAudioElement>(null);

  // Fetch demo voices on mount
  useEffect(() => {
    async function loadVoices() {
      try {
        const demoVoices = await fetchDemoVoices();
        setVoices(demoVoices);
        if (demoVoices.length > 0) {
          setSelectedVoiceId(demoVoices[0].voice_id);
        }
      } catch {
        setError('Failed to load voices');
      }
    }
    loadVoices();
  }, []);

  // Cleanup audio URL on unmount
  useEffect(() => {
    return () => {
      if (audioUrl) {
        URL.revokeObjectURL(audioUrl);
      }
    };
  }, [audioUrl]);

  const handleGeneratePreview = async () => {
    if (!text.trim() || !selectedVoiceId) return;

    setIsLoading(true);
    setError(null);

    // Cleanup previous audio
    if (audioUrl) {
      URL.revokeObjectURL(audioUrl);
      setAudioUrl(null);
    }

    try {
      const audioBlob = await generateTTSPreview({
        text: text.trim(),
        voice_id: selectedVoiceId,
        settings,
      });

      const url = URL.createObjectURL(audioBlob);
      setAudioUrl(url);

      // Auto-play the audio
      if (audioRef.current) {
        audioRef.current.load();
        audioRef.current.play();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to generate preview');
    } finally {
      setIsLoading(false);
    }
  };

  const charCount = text.length;
  const isOverLimit = charCount > TTS_PREVIEW_CHAR_LIMIT;
  const canGenerate = text.trim().length > 0 && selectedVoiceId && !isOverLimit && !isLoading;

  return (
    <div className="bg-white rounded-lg shadow-md p-6 max-w-2xl mx-auto">
      <h2 className="text-2xl font-bold text-gray-900 mb-4">Try Text-to-Speech</h2>
      
      {/* Voice Selector */}
      <div className="mb-4">
        <label htmlFor="voice-select" className="block text-sm font-medium text-gray-700 mb-1">
          Select Voice
        </label>
        <select
          id="voice-select"
          value={selectedVoiceId}
          onChange={(e) => setSelectedVoiceId(e.target.value)}
          className="w-full px-3 py-2 border border-gray-300 rounded-md shadow-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
        >
          {voices.map((voice) => (
            <option key={voice.voice_id} value={voice.voice_id}>
              {voice.name}
            </option>
          ))}
        </select>
      </div>

      {/* TTS Settings */}
      <div className="mb-4 grid grid-cols-3 gap-4">
        <div>
          <label htmlFor="stability" className="block text-sm font-medium text-gray-700 mb-1">
            Stability: {settings.stability.toFixed(2)}
          </label>
          <input
            id="stability"
            type="range"
            min="0"
            max="1"
            step="0.05"
            value={settings.stability}
            onChange={(e) => setSettings({ ...settings, stability: parseFloat(e.target.value) })}
            className="w-full"
          />
        </div>
        <div>
          <label htmlFor="similarity" className="block text-sm font-medium text-gray-700 mb-1">
            Similarity: {settings.similarity_boost.toFixed(2)}
          </label>
          <input
            id="similarity"
            type="range"
            min="0"
            max="1"
            step="0.05"
            value={settings.similarity_boost}
            onChange={(e) => setSettings({ ...settings, similarity_boost: parseFloat(e.target.value) })}
            className="w-full"
          />
        </div>
        <div>
          <label htmlFor="style" className="block text-sm font-medium text-gray-700 mb-1">
            Style: {settings.style.toFixed(2)}
          </label>
          <input
            id="style"
            type="range"
            min="0"
            max="1"
            step="0.05"
            value={settings.style}
            onChange={(e) => setSettings({ ...settings, style: parseFloat(e.target.value) })}
            className="w-full"
          />
        </div>
      </div>

      {/* Text Input */}
      <div className="mb-4">
        <label htmlFor="preview-text" className="block text-sm font-medium text-gray-700 mb-1">
          Enter text to preview
        </label>
        <textarea
          id="preview-text"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Type or paste text here to hear it spoken..."
          rows={4}
          className={`w-full px-3 py-2 border rounded-md shadow-sm focus:outline-none focus:ring-2 focus:ring-blue-500 ${
            isOverLimit ? 'border-red-500' : 'border-gray-300'
          }`}
        />
        <div className={`text-sm mt-1 ${isOverLimit ? 'text-red-600' : 'text-gray-500'}`}>
          {charCount} / {TTS_PREVIEW_CHAR_LIMIT} characters
        </div>
      </div>

      {/* Error Message */}
      {error && (
        <div className="mb-4 p-3 bg-red-50 border border-red-200 rounded-md text-red-700 text-sm">
          {error}
        </div>
      )}

      {/* Generate Button */}
      <button
        onClick={handleGeneratePreview}
        disabled={!canGenerate}
        className={`w-full py-2 px-4 rounded-md font-medium transition-colors ${
          canGenerate
            ? 'bg-blue-600 text-white hover:bg-blue-700'
            : 'bg-gray-300 text-gray-500 cursor-not-allowed'
        }`}
      >
        {isLoading ? 'Generating...' : 'Generate Preview'}
      </button>

      {/* Audio Player */}
      {audioUrl && (
        <div className="mt-4">
          <audio ref={audioRef} controls className="w-full">
            <source src={audioUrl} type="audio/mpeg" />
            Your browser does not support the audio element.
          </audio>
        </div>
      )}
    </div>
  );
}
