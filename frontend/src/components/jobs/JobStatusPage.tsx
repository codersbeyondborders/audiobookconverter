import { useState, useEffect, useCallback } from 'react';
import { useAuth } from '../../contexts/AuthContext';
import { getJob, retryJob, JOB_STATE_INFO } from '../../api/jobs';
import type { JobResponse, JobState } from '../../api/jobs';

interface JobStatusPageProps {
  jobId: string;
  onBack?: () => void;
  onViewBook?: (bookId: string) => void;
}

// Order of states for progress visualization
const STATE_ORDER: JobState[] = [
  'VALIDATING',
  'EXTRACTING',
  'SEGMENTING',
  'CHUNKING',
  'TTS',
  'STITCHING',
  'READY',
];

export function JobStatusPage({ jobId, onBack, onViewBook }: JobStatusPageProps) {
  const { user } = useAuth();
  const [job, setJob] = useState<JobResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [retrying, setRetrying] = useState(false);

  const fetchJob = useCallback(async () => {
    if (!user) return;

    try {
      const token = await user.getIdToken();
      const jobData = await getJob(jobId, token);
      setJob(jobData);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to fetch job');
    } finally {
      setLoading(false);
    }
  }, [jobId, user]);

  // Initial fetch and polling
  useEffect(() => {
    fetchJob();
  }, [fetchJob]);

  // Polling for updates while job is in progress
  useEffect(() => {
    if (!job || job.state === 'READY' || job.state === 'FAILED') {
      return;
    }

    const interval = setInterval(() => {
      fetchJob();
    }, 3000);

    return () => clearInterval(interval);
  }, [job, fetchJob]);

  const handleRetry = async () => {
    if (!user || !job) return;

    setRetrying(true);
    try {
      const token = await user.getIdToken();
      await retryJob(jobId, token);
      // Refetch to get updated state
      await fetchJob();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to retry job');
    } finally {
      setRetrying(false);
    }
  };

  const getStateIndex = (state: JobState): number => {
    if (state === 'FAILED') return -1;
    return STATE_ORDER.indexOf(state);
  };

  const isStateComplete = (state: JobState, currentState: JobState): boolean => {
    if (currentState === 'FAILED') return false;
    const currentIndex = getStateIndex(currentState);
    const stateIndex = getStateIndex(state);
    return stateIndex < currentIndex;
  };

  const isStateCurrent = (state: JobState, currentState: JobState): boolean => {
    return state === currentState;
  };

  if (loading) {
    return (
      <div className="max-w-2xl mx-auto">
        <div className="bg-white rounded-lg shadow-md p-8">
          <div className="flex items-center justify-center">
            <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600" />
            <span className="ml-3 text-gray-600">Loading job status...</span>
          </div>
        </div>
      </div>
    );
  }

  if (error && !job) {
    return (
      <div className="max-w-2xl mx-auto">
        <div className="bg-white rounded-lg shadow-md p-8">
          <div className="text-center">
            <div className="text-red-500 text-lg mb-4">{error}</div>
            {onBack && (
              <button
                onClick={onBack}
                className="text-blue-600 hover:text-blue-700"
              >
                Go Back
              </button>
            )}
          </div>
        </div>
      </div>
    );
  }

  if (!job) return null;

  const stateInfo = JOB_STATE_INFO[job.state];
  const isComplete = job.state === 'READY';
  const isFailed = job.state === 'FAILED';

  return (
    <div className="max-w-2xl mx-auto">
      <div className="bg-white rounded-lg shadow-md p-8">
        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <div>
            <h2 className="text-2xl font-bold text-gray-900">
              Conversion Status
            </h2>
            <p className="text-sm text-gray-500 mt-1">Job ID: {job.id}</p>
          </div>
          {onBack && (
            <button
              onClick={onBack}
              className="text-gray-500 hover:text-gray-700"
            >
              ← Back
            </button>
          )}
        </div>

        {/* Current State Banner */}
        <div
          className={`rounded-lg p-4 mb-6 ${
            isComplete
              ? 'bg-green-50 border border-green-200'
              : isFailed
              ? 'bg-red-50 border border-red-200'
              : 'bg-blue-50 border border-blue-200'
          }`}
        >
          <div className="flex items-center">
            {isComplete ? (
              <svg
                className="w-6 h-6 text-green-500 mr-3"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M5 13l4 4L19 7"
                />
              </svg>
            ) : isFailed ? (
              <svg
                className="w-6 h-6 text-red-500 mr-3"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M6 18L18 6M6 6l12 12"
                />
              </svg>
            ) : (
              <div className="animate-spin rounded-full h-6 w-6 border-b-2 border-blue-600 mr-3" />
            )}
            <div>
              <h3
                className={`font-semibold ${
                  isComplete
                    ? 'text-green-800'
                    : isFailed
                    ? 'text-red-800'
                    : 'text-blue-800'
                }`}
              >
                {stateInfo.label}
              </h3>
              <p
                className={`text-sm ${
                  isComplete
                    ? 'text-green-600'
                    : isFailed
                    ? 'text-red-600'
                    : 'text-blue-600'
                }`}
              >
                {stateInfo.description}
              </p>
            </div>
          </div>
        </div>

        {/* Progress Bar */}
        {!isFailed && (
          <div className="mb-6">
            <div className="flex justify-between text-sm text-gray-600 mb-2">
              <span>Progress</span>
              <span>{stateInfo.progress}%</span>
            </div>
            <div className="w-full bg-gray-200 rounded-full h-2">
              <div
                className={`h-2 rounded-full transition-all duration-500 ${
                  isComplete ? 'bg-green-500' : 'bg-blue-600'
                }`}
                style={{ width: `${stateInfo.progress}%` }}
              />
            </div>
          </div>
        )}

        {/* State Steps */}
        <div className="space-y-3 mb-6">
          {STATE_ORDER.map((state, index) => {
            const info = JOB_STATE_INFO[state];
            const isCompleted = isStateComplete(state, job.state);
            const isCurrent = isStateCurrent(state, job.state);

            return (
              <div
                key={state}
                className={`flex items-center p-3 rounded-lg ${
                  isCurrent
                    ? 'bg-blue-50 border border-blue-200'
                    : isCompleted
                    ? 'bg-gray-50'
                    : 'bg-white'
                }`}
              >
                <div
                  className={`w-8 h-8 rounded-full flex items-center justify-center mr-3 ${
                    isCompleted
                      ? 'bg-green-500 text-white'
                      : isCurrent
                      ? 'bg-blue-500 text-white'
                      : 'bg-gray-200 text-gray-500'
                  }`}
                >
                  {isCompleted ? (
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
                        d="M5 13l4 4L19 7"
                      />
                    </svg>
                  ) : (
                    <span className="text-sm font-medium">{index + 1}</span>
                  )}
                </div>
                <div>
                  <p
                    className={`font-medium ${
                      isCompleted || isCurrent
                        ? 'text-gray-900'
                        : 'text-gray-400'
                    }`}
                  >
                    {info.label}
                  </p>
                  <p
                    className={`text-sm ${
                      isCompleted || isCurrent
                        ? 'text-gray-600'
                        : 'text-gray-400'
                    }`}
                  >
                    {info.description}
                  </p>
                </div>
              </div>
            );
          })}
        </div>

        {/* Error Details */}
        {isFailed && job.error && (
          <div className="bg-red-50 border border-red-200 rounded-lg p-4 mb-6">
            <h4 className="font-semibold text-red-800 mb-2">Error Details</h4>
            <p className="text-red-700 text-sm mb-1">
              <span className="font-medium">Code:</span> {job.error.code}
            </p>
            <p className="text-red-700 text-sm">{job.error.message}</p>
          </div>
        )}

        {/* Actions */}
        <div className="flex gap-4">
          {isFailed && (
            <button
              onClick={handleRetry}
              disabled={retrying}
              className="flex-1 bg-blue-600 text-white py-3 px-4 rounded-lg font-medium hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
            >
              {retrying ? (
                <span className="flex items-center justify-center">
                  <div className="animate-spin rounded-full h-5 w-5 border-b-2 border-white mr-2" />
                  Retrying...
                </span>
              ) : (
                'Retry Conversion'
              )}
            </button>
          )}

          {isComplete && (
            <button
              onClick={() => {
                if (onViewBook && job.book_id) {
                  onViewBook(job.book_id);
                }
              }}
              className="flex-1 bg-green-600 text-white py-3 px-4 rounded-lg font-medium hover:bg-green-700 transition-colors"
            >
              Listen to Audiobook
            </button>
          )}
        </div>

        {/* Timestamps */}
        <div className="mt-6 pt-4 border-t border-gray-200 text-sm text-gray-500">
          <p>
            Created: {new Date(job.created_at).toLocaleString()}
          </p>
          <p>
            Last Updated: {new Date(job.updated_at).toLocaleString()}
          </p>
        </div>
      </div>
    </div>
  );
}
