import { useState, useEffect, useCallback } from 'react';
import type { VoiceResponse } from '../../api/voices';
import {
  getVoices,
  getVoiceSampleUploadUrl,
  uploadVoiceSampleToSignedUrl,
  cloneVoice,
  deleteVoice,
} from '../../api/voices';
import { useAuth } from '../../contexts/AuthContext';

type LoadingState = 'loading' | 'loaded' | 'error';
type WizardStep = 'list' | 'upload' | 'confirm' | 'processing';

interface UploadedSample {
  file: File;
  blobPath: string;
  progress: number;
  uploaded: boolean;
}

export function VoicesPage() {
  const { user } = useAuth();
  const [voices, setVoices] = useState<VoiceResponse[]>([]);
  const [loadingState, setLoadingState] = useState<LoadingState>('loading');
  const [error, setError] = useState<string | null>(null);
  const [retryCount, setRetryCount] = useState(0);

  // Wizard state
  const [wizardStep, setWizardStep] = useState<WizardStep>('list');
  const [voiceName, setVoiceName] = useState('');
  const [samples, setSamples] = useState<UploadedSample[]>([]);
  const [consentChecked, setConsentChecked] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [isCloning, setIsCloning] = useState(false);
  const [cloneError, setCloneError] = useState<string | null>(null);

  // Delete confirmation
  const [deleteConfirmId, setDeleteConfirmId] = useState<string | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  const loadVoices = useCallback(async () => {
    if (!user) return;

    setLoadingState('loading');
    setError(null);

    try {
      const token = await user.getIdToken();
      const voicesData = await getVoices(token);
      setVoices(voicesData);
      setLoadingState('loaded');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load voices');
      setLoadingState('error');
    }
  }, [user]);

  useEffect(() => {
    loadVoices();
  }, [loadVoices, retryCount]);

  const handleRetry = () => {
    setRetryCount((c) => c + 1);
  };

  const resetWizard = () => {
    setWizardStep('list');
    setVoiceName('');
    setSamples([]);
    setConsentChecked(false);
    setCloneError(null);
  };

  const handleFileSelect = async (files: FileList | null) => {
    if (!files || !user) return;

    const validFiles = Array.from(files).filter((file) => {
      const validTypes = ['audio/mpeg', 'audio/wav', 'audio/ogg', 'audio/mp3'];
      return validTypes.includes(file.type);
    });

    if (validFiles.length === 0) {
      setCloneError('Please select valid audio files (MP3, WAV, or OGG)');
      return;
    }

    if (samples.length + validFiles.length > 25) {
      setCloneError('Maximum 25 samples allowed');
      return;
    }

    setIsUploading(true);
    setCloneError(null);

    try {
      const token = await user.getIdToken();

      for (const file of validFiles) {
        // Get upload URL
        const { url, blob_path } = await getVoiceSampleUploadUrl(
          {
            filename: file.name,
            content_type: file.type,
          },
          token
        );

        // Add to samples list with 0 progress
        const newSample: UploadedSample = {
          file,
          blobPath: blob_path,
          progress: 0,
          uploaded: false,
        };
        setSamples((prev) => [...prev, newSample]);

        // Upload file
        await uploadVoiceSampleToSignedUrl(url, file, file.type, (progress) => {
          setSamples((prev) =>
            prev.map((s) =>
              s.blobPath === blob_path ? { ...s, progress } : s
            )
          );
        });

        // Mark as uploaded
        setSamples((prev) =>
          prev.map((s) =>
            s.blobPath === blob_path ? { ...s, uploaded: true, progress: 100 } : s
          )
        );
      }
    } catch (err) {
      setCloneError(err instanceof Error ? err.message : 'Failed to upload samples');
    } finally {
      setIsUploading(false);
    }
  };

  const removeSample = (blobPath: string) => {
    setSamples((prev) => prev.filter((s) => s.blobPath !== blobPath));
  };

  const handleCloneVoice = async () => {
    if (!user || !voiceName.trim() || samples.length === 0 || !consentChecked) {
      return;
    }

    setIsCloning(true);
    setCloneError(null);
    setWizardStep('processing');

    try {
      const token = await user.getIdToken();
      await cloneVoice(
        {
          name: voiceName.trim(),
          sample_paths: samples.map((s) => s.blobPath),
          consent_acknowledged: true,
        },
        token
      );

      // Refresh voices list and reset wizard
      await loadVoices();
      resetWizard();
    } catch (err) {
      setCloneError(err instanceof Error ? err.message : 'Failed to clone voice');
      setWizardStep('confirm');
    } finally {
      setIsCloning(false);
    }
  };

  const handleDeleteVoice = async (voiceId: string) => {
    if (!user) return;

    setIsDeleting(true);

    try {
      const token = await user.getIdToken();
      await deleteVoice(voiceId, token);
      setVoices((prev) => prev.filter((v) => v.id !== voiceId));
      setDeleteConfirmId(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete voice');
    } finally {
      setIsDeleting(false);
    }
  };

  // Check if user email is verified
  const isEmailVerified = user?.emailVerified ?? false;

  // Separate demo and custom voices
  const demoVoices = voices.filter((v) => v.is_demo);
  const customVoices = voices.filter((v) => !v.is_demo);

  if (loadingState === 'loading') {
    return (
      <div className="max-w-4xl mx-auto">
        <h1 className="text-2xl font-bold text-gray-900 mb-8">Voice Management</h1>
        <div className="animate-pulse space-y-4">
          {[1, 2, 3].map((i) => (
            <div key={i} className="bg-gray-200 rounded-lg h-20" />
          ))}
        </div>
      </div>
    );
  }

  if (loadingState === 'error') {
    return (
      <div className="max-w-4xl mx-auto">
        <h1 className="text-2xl font-bold text-gray-900 mb-8">Voice Management</h1>
        <div className="bg-red-50 border border-red-200 rounded-lg p-6 text-center">
          <h3 className="text-lg font-medium text-red-800 mb-2">Failed to load voices</h3>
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

  // Wizard views
  if (wizardStep !== 'list') {
    return (
      <div className="max-w-2xl mx-auto">
        <button
          onClick={resetWizard}
          className="flex items-center gap-2 text-gray-600 hover:text-gray-900 mb-6"
        >
          <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
          </svg>
          Back to Voices
        </button>

        <div className="bg-white rounded-lg shadow-sm p-6">
          <h2 className="text-xl font-bold text-gray-900 mb-6">Clone a Voice</h2>

          {/* Progress steps */}
          <div className="flex items-center mb-8">
            {['Upload Samples', 'Confirm & Clone'].map((step, index) => (
              <div key={step} className="flex items-center">
                <div
                  className={`w-8 h-8 rounded-full flex items-center justify-center text-sm font-medium ${
                    (wizardStep === 'upload' && index === 0) ||
                    (wizardStep === 'confirm' && index <= 1) ||
                    wizardStep === 'processing'
                      ? 'bg-blue-600 text-white'
                      : 'bg-gray-200 text-gray-600'
                  }`}
                >
                  {index + 1}
                </div>
                <span className="ml-2 text-sm text-gray-600">{step}</span>
                {index < 1 && <div className="w-12 h-0.5 bg-gray-200 mx-4" />}
              </div>
            ))}
          </div>

          {cloneError && (
            <div className={`rounded-lg p-4 mb-6 ${
              cloneError.includes('upgrade') || cloneError.includes('subscription')
                ? 'bg-amber-50 border border-amber-200'
                : 'bg-red-50 border border-red-200'
            }`}>
              {cloneError.includes('upgrade') || cloneError.includes('subscription') ? (
                <div className="flex items-start gap-3">
                  <svg className="w-6 h-6 text-amber-500 flex-shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 10V3L4 14h7v7l9-11h-7z" />
                  </svg>
                  <div>
                    <h4 className="font-medium text-amber-800 mb-1">Upgrade Required</h4>
                    <p className="text-amber-700 text-sm mb-3">
                      Voice cloning requires an upgraded ElevenLabs subscription. Upgrade your plan to create custom voice clones.
                    </p>
                    <a
                      href="https://elevenlabs.io/subscription"
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 text-sm font-medium text-amber-800 hover:text-amber-900"
                    >
                      Upgrade on ElevenLabs
                      <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14" />
                      </svg>
                    </a>
                  </div>
                </div>
              ) : (
                <p className="text-red-600">{cloneError}</p>
              )}
            </div>
          )}

          {wizardStep === 'upload' && (
            <div>
              <div className="mb-6">
                <label className="block text-sm font-medium text-gray-700 mb-2">
                  Voice Name
                </label>
                <input
                  type="text"
                  value={voiceName}
                  onChange={(e) => setVoiceName(e.target.value)}
                  placeholder="Enter a name for your voice"
                  className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                />
              </div>

              <div className="mb-6">
                <label className="block text-sm font-medium text-gray-700 mb-2">
                  Voice Samples
                </label>
                <p className="text-sm text-gray-500 mb-4">
                  Upload 1-25 audio samples of the voice you want to clone. For best results,
                  use clear recordings with minimal background noise.
                </p>

                <div
                  className="border-2 border-dashed border-gray-300 rounded-lg p-8 text-center hover:border-blue-400 transition-colors cursor-pointer"
                  onClick={() => document.getElementById('sample-input')?.click()}
                >
                  <input
                    id="sample-input"
                    type="file"
                    accept="audio/mpeg,audio/wav,audio/ogg,audio/mp3"
                    multiple
                    className="hidden"
                    onChange={(e) => handleFileSelect(e.target.files)}
                    disabled={isUploading}
                  />
                  <svg className="w-12 h-12 text-gray-400 mx-auto mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
                  </svg>
                  <p className="text-gray-600">
                    {isUploading ? 'Uploading...' : 'Click to upload or drag and drop'}
                  </p>
                  <p className="text-sm text-gray-400 mt-1">MP3, WAV, or OGG files</p>
                </div>

                {/* Uploaded samples list */}
                {samples.length > 0 && (
                  <div className="mt-4 space-y-2">
                    {samples.map((sample) => (
                      <div
                        key={sample.blobPath}
                        className="flex items-center justify-between bg-gray-50 rounded-lg p-3"
                      >
                        <div className="flex items-center gap-3 flex-1 min-w-0">
                          <svg className="w-5 h-5 text-gray-400 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 19V6l12-3v13M9 19c0 1.105-1.343 2-3 2s-3-.895-3-2 1.343-2 3-2 3 .895 3 2zm12-3c0 1.105-1.343 2-3 2s-3-.895-3-2 1.343-2 3-2 3 .895 3 2zM9 10l12-3" />
                          </svg>
                          <span className="text-sm text-gray-700 truncate">{sample.file.name}</span>
                        </div>
                        {sample.uploaded ? (
                          <div className="flex items-center gap-2">
                            <svg className="w-5 h-5 text-green-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                            </svg>
                            <button
                              onClick={() => removeSample(sample.blobPath)}
                              className="text-gray-400 hover:text-red-500"
                            >
                              <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                              </svg>
                            </button>
                          </div>
                        ) : (
                          <div className="w-24">
                            <div className="bg-gray-200 rounded-full h-2">
                              <div
                                className="bg-blue-600 h-2 rounded-full transition-all"
                                style={{ width: `${sample.progress}%` }}
                              />
                            </div>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="flex justify-end">
                <button
                  onClick={() => setWizardStep('confirm')}
                  disabled={!voiceName.trim() || samples.length === 0 || isUploading}
                  className="bg-blue-600 text-white px-6 py-2 rounded-lg hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  Continue
                </button>
              </div>
            </div>
          )}

          {wizardStep === 'confirm' && (
            <div>
              <div className="bg-gray-50 rounded-lg p-4 mb-6">
                <h3 className="font-medium text-gray-900 mb-2">Voice Details</h3>
                <p className="text-sm text-gray-600">Name: {voiceName}</p>
                <p className="text-sm text-gray-600">Samples: {samples.length} file(s)</p>
              </div>

              <div className="bg-yellow-50 border border-yellow-200 rounded-lg p-4 mb-6">
                <h3 className="font-medium text-yellow-800 mb-2">Important Notice</h3>
                <p className="text-sm text-yellow-700">
                  Voice cloning should only be used with voices you have permission to clone.
                  By proceeding, you confirm that you have the necessary rights to use these
                  voice samples.
                </p>
              </div>

              <label className="flex items-start gap-3 mb-6 cursor-pointer">
                <input
                  type="checkbox"
                  checked={consentChecked}
                  onChange={(e) => setConsentChecked(e.target.checked)}
                  className="mt-1 w-4 h-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500"
                />
                <span className="text-sm text-gray-700">
                  I confirm that I have the right to clone this voice and agree to use it
                  responsibly in accordance with applicable laws and regulations.
                </span>
              </label>

              <div className="flex justify-between">
                <button
                  onClick={() => setWizardStep('upload')}
                  className="text-gray-600 hover:text-gray-900"
                >
                  Back
                </button>
                <button
                  onClick={handleCloneVoice}
                  disabled={!consentChecked || isCloning}
                  className="bg-blue-600 text-white px-6 py-2 rounded-lg hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  Clone Voice
                </button>
              </div>
            </div>
          )}

          {wizardStep === 'processing' && (
            <div className="text-center py-8">
              <svg className="w-16 h-16 text-blue-600 animate-spin mx-auto mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
              </svg>
              <h3 className="text-lg font-medium text-gray-900 mb-2">Cloning Voice...</h3>
              <p className="text-gray-600">
                This may take a few moments. Please don't close this page.
              </p>
            </div>
          )}
        </div>
      </div>
    );
  }

  // Main voice list view
  return (
    <div className="max-w-4xl mx-auto">
      <div className="flex items-center justify-between mb-8">
        <h1 className="text-2xl font-bold text-gray-900">Voice Management</h1>
        {isEmailVerified ? (
          <button
            onClick={() => setWizardStep('upload')}
            className="flex items-center gap-2 bg-blue-600 text-white px-4 py-2 rounded-lg hover:bg-blue-700"
          >
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
            </svg>
            Clone New Voice
          </button>
        ) : (
          <div className="bg-yellow-50 border border-yellow-200 rounded-lg px-4 py-2">
            <p className="text-sm text-yellow-700">
              Verify your email to clone voices
            </p>
          </div>
        )}
      </div>

      {/* Custom Voices Section */}
      <div className="mb-8">
        <h2 className="text-lg font-semibold text-gray-900 mb-4">My Cloned Voices</h2>
        {customVoices.length === 0 ? (
          <div className="bg-white rounded-lg shadow-sm p-8 text-center">
            <svg className="w-12 h-12 text-gray-300 mx-auto mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 11a7 7 0 01-7 7m0 0a7 7 0 01-7-7m7 7v4m0 0H8m4 0h4m-4-8a3 3 0 01-3-3V5a3 3 0 116 0v6a3 3 0 01-3 3z" />
            </svg>
            <h3 className="text-gray-900 font-medium mb-2">No cloned voices yet</h3>
            <p className="text-gray-500 text-sm">
              Clone a voice to create personalized audiobook narrations.
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {customVoices.map((voice) => (
              <div
                key={voice.id}
                className="bg-white rounded-lg shadow-sm p-4 flex items-center justify-between"
              >
                <div className="flex items-center gap-4">
                  <div className="w-10 h-10 bg-purple-100 rounded-full flex items-center justify-center">
                    <svg className="w-5 h-5 text-purple-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 11a7 7 0 01-7 7m0 0a7 7 0 01-7-7m7 7v4m0 0H8m4 0h4m-4-8a3 3 0 01-3-3V5a3 3 0 116 0v6a3 3 0 01-3 3z" />
                    </svg>
                  </div>
                  <div>
                    <h3 className="font-medium text-gray-900">{voice.name}</h3>
                    <p className="text-sm text-gray-500">
                      Created {new Date(voice.created_at).toLocaleDateString()}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  {deleteConfirmId === voice.id ? (
                    <>
                      <span className="text-sm text-gray-600 mr-2">Delete?</span>
                      <button
                        onClick={() => handleDeleteVoice(voice.id)}
                        disabled={isDeleting}
                        className="text-red-600 hover:text-red-700 text-sm font-medium"
                      >
                        {isDeleting ? 'Deleting...' : 'Yes'}
                      </button>
                      <button
                        onClick={() => setDeleteConfirmId(null)}
                        className="text-gray-600 hover:text-gray-700 text-sm"
                      >
                        No
                      </button>
                    </>
                  ) : (
                    <button
                      onClick={() => setDeleteConfirmId(voice.id)}
                      className="text-gray-400 hover:text-red-500"
                    >
                      <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                      </svg>
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Demo Voices Section */}
      <div>
        <h2 className="text-lg font-semibold text-gray-900 mb-4">Demo Voices</h2>
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-3">
          {demoVoices.slice(0, 12).map((voice) => (
            <div
              key={voice.id}
              className="bg-white rounded-lg shadow-sm p-4 text-center"
            >
              <div className="w-10 h-10 bg-blue-100 rounded-full flex items-center justify-center mx-auto mb-2">
                <svg className="w-5 h-5 text-blue-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 11a7 7 0 01-7 7m0 0a7 7 0 01-7-7m7 7v4m0 0H8m4 0h4m-4-8a3 3 0 01-3-3V5a3 3 0 116 0v6a3 3 0 01-3 3z" />
                </svg>
              </div>
              <h3 className="font-medium text-gray-900 text-sm">{voice.name}</h3>
              <span className="text-xs text-gray-400">Demo</span>
            </div>
          ))}
        </div>
        {demoVoices.length > 12 && (
          <p className="text-sm text-gray-500 mt-4 text-center">
            And {demoVoices.length - 12} more demo voices available
          </p>
        )}
      </div>
    </div>
  );
}
