// Convert Page - PDF Upload Wizard

import { useState } from 'react';
import { FileUploader } from './FileUploader';
import { useAuth } from '../../contexts/AuthContext';
import {
  createBook,
  getUploadUrl,
  uploadPdfToSignedUrl,
  validatePdf,
  type BookResponse,
} from '../../api/books';
import { createJob } from '../../api/jobs';

type WizardStep = 'upload' | 'validating' | 'complete' | 'starting' | 'error';

interface ValidationStatus {
  type: 'DIGITAL' | 'SCANNED' | 'HYBRID';
  requiresOcr: boolean;
  pageCount: number;
  warnings: string[];
  errors: string[];
}

interface ConvertPageProps {
  onJobCreated?: (jobId: string) => void;
}

export function ConvertPage({ onJobCreated }: ConvertPageProps) {
  const { user, getToken } = useAuth();
  const [step, setStep] = useState<WizardStep>('upload');
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [isUploading, setIsUploading] = useState(false);
  const [book, setBook] = useState<BookResponse | null>(null);
  const [validationStatus, setValidationStatus] = useState<ValidationStatus | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Form state
  const [title, setTitle] = useState('');
  const [author, setAuthor] = useState('');

  const handleFileSelect = (file: File) => {
    setSelectedFile(file);
    setError(null);
    // Auto-fill title from filename
    if (!title) {
      const nameWithoutExt = file.name.replace(/\.pdf$/i, '');
      setTitle(nameWithoutExt);
    }
  };

  const handleUpload = async () => {
    if (!selectedFile || !title.trim()) {
      setError('Please select a file and enter a title');
      return;
    }

    try {
      setIsUploading(true);
      setError(null);

      // Get auth token
      const token = await getToken();
      if (!token) {
        throw new Error('Please sign in to upload files');
      }

      // Step 1: Create book record
      const bookResponse = await createBook(
        { title: title.trim(), author: author.trim() || undefined },
        token
      );
      setBook(bookResponse);

      // Step 2: Get signed URL
      const { url: signedUrl } = await getUploadUrl(bookResponse.id, token);

      // Step 3: Upload file to signed URL
      await uploadPdfToSignedUrl(signedUrl, selectedFile, setUploadProgress);

      // Step 4: Validate PDF
      setStep('validating');
      const validation = await validatePdf(bookResponse.id, token);

      setValidationStatus({
        type: validation.type,
        requiresOcr: validation.requires_ocr,
        pageCount: validation.page_count,
        warnings: validation.warnings,
        errors: validation.errors,
      });

      if (validation.errors.length > 0) {
        setStep('error');
        setError(validation.errors.join('. '));
      } else {
        setStep('complete');
      }
    } catch (err) {
      setStep('error');
      setError(err instanceof Error ? err.message : 'Upload failed');
    } finally {
      setIsUploading(false);
    }
  };

  const handleStartConversion = async () => {
    if (!book) return;

    try {
      setStep('starting');
      const token = await getToken();
      if (!token) {
        throw new Error('Please sign in to start conversion');
      }

      // Create job with default voice (demo voice)
      const job = await createJob(
        {
          book_id: book.id,
          voice_id: 'EXAVITQu4vr4xnSDxMaL', // Default ElevenLabs demo voice (Sarah)
        },
        token
      );

      // Navigate to job status page
      if (onJobCreated) {
        onJobCreated(job.id);
      }
    } catch (err) {
      setStep('error');
      setError(err instanceof Error ? err.message : 'Failed to start conversion');
    }
  };

  const handleReset = () => {
    setStep('upload');
    setSelectedFile(null);
    setUploadProgress(0);
    setBook(null);
    setValidationStatus(null);
    setError(null);
    setTitle('');
    setAuthor('');
  };

  if (!user) {
    return (
      <div className="max-w-2xl mx-auto p-6">
        <div className="bg-yellow-50 border border-yellow-200 rounded-lg p-4 text-center">
          <p className="text-yellow-800">Please sign in to upload and convert PDFs.</p>
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-2xl mx-auto p-6">
      <h1 className="text-2xl font-bold text-gray-900 mb-6">Convert PDF to Audiobook</h1>

      {step === 'upload' && (
        <div className="space-y-6">
          {/* Book Details Form */}
          <div className="bg-white rounded-lg shadow p-6 space-y-4">
            <h2 className="text-lg font-medium text-gray-900">Book Details</h2>
            
            <div>
              <label htmlFor="title" className="block text-sm font-medium text-gray-700">
                Title <span className="text-red-500">*</span>
              </label>
              <input
                type="text"
                id="title"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className="mt-1 block w-full rounded-md border-gray-300 shadow-sm focus:border-blue-500 focus:ring-blue-500 sm:text-sm"
                placeholder="Enter book title"
              />
            </div>

            <div>
              <label htmlFor="author" className="block text-sm font-medium text-gray-700">
                Author (optional)
              </label>
              <input
                type="text"
                id="author"
                value={author}
                onChange={(e) => setAuthor(e.target.value)}
                className="mt-1 block w-full rounded-md border-gray-300 shadow-sm focus:border-blue-500 focus:ring-blue-500 sm:text-sm"
                placeholder="Enter author name"
              />
            </div>
          </div>

          {/* File Upload */}
          <div className="bg-white rounded-lg shadow p-6">
            <h2 className="text-lg font-medium text-gray-900 mb-4">Upload PDF</h2>
            <FileUploader
              onFileSelect={handleFileSelect}
              accept="application/pdf"
              maxSizeMB={100}
              uploadProgress={uploadProgress}
              isUploading={isUploading}
            />
            
            {selectedFile && !isUploading && (
              <div className="mt-4 flex items-center justify-between bg-gray-50 rounded-lg p-3">
                <div className="flex items-center space-x-3">
                  <svg className="h-8 w-8 text-red-500" fill="currentColor" viewBox="0 0 20 20">
                    <path fillRule="evenodd" d="M4 4a2 2 0 012-2h4.586A2 2 0 0112 2.586L15.414 6A2 2 0 0116 7.414V16a2 2 0 01-2 2H6a2 2 0 01-2-2V4z" clipRule="evenodd" />
                  </svg>
                  <div>
                    <p className="text-sm font-medium text-gray-900">{selectedFile.name}</p>
                    <p className="text-xs text-gray-500">
                      {(selectedFile.size / (1024 * 1024)).toFixed(2)} MB
                    </p>
                  </div>
                </div>
                <button
                  onClick={() => setSelectedFile(null)}
                  className="text-gray-400 hover:text-gray-600"
                >
                  <svg className="h-5 w-5" fill="currentColor" viewBox="0 0 20 20">
                    <path fillRule="evenodd" d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z" clipRule="evenodd" />
                  </svg>
                </button>
              </div>
            )}
          </div>

          {error && (
            <div className="bg-red-50 border border-red-200 rounded-lg p-4">
              <p className="text-sm text-red-800">{error}</p>
            </div>
          )}

          <button
            onClick={handleUpload}
            disabled={!selectedFile || !title.trim() || isUploading}
            className="w-full bg-blue-600 text-white py-3 px-4 rounded-lg font-medium hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
          >
            {isUploading ? 'Uploading...' : 'Upload and Validate'}
          </button>
        </div>
      )}

      {step === 'validating' && (
        <div className="bg-white rounded-lg shadow p-8 text-center">
          <div className="flex justify-center mb-4">
            <svg
              className="animate-spin h-12 w-12 text-blue-600"
              xmlns="http://www.w3.org/2000/svg"
              fill="none"
              viewBox="0 0 24 24"
            >
              <circle
                className="opacity-25"
                cx="12"
                cy="12"
                r="10"
                stroke="currentColor"
                strokeWidth="4"
              />
              <path
                className="opacity-75"
                fill="currentColor"
                d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
              />
            </svg>
          </div>
          <h2 className="text-lg font-medium text-gray-900 mb-2">Validating PDF</h2>
          <p className="text-sm text-gray-600">
            Checking file structure, security, and content type...
          </p>
        </div>
      )}

      {step === 'complete' && validationStatus && (
        <div className="space-y-6">
          <div className="bg-green-50 border border-green-200 rounded-lg p-6">
            <div className="flex items-center space-x-3 mb-4">
              <svg className="h-8 w-8 text-green-500" fill="currentColor" viewBox="0 0 20 20">
                <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clipRule="evenodd" />
              </svg>
              <h2 className="text-lg font-medium text-green-800">PDF Validated Successfully</h2>
            </div>
            
            {book && (
              <p className="text-sm text-gray-700 mb-4">
                <span className="font-medium">{book.title}</span>
                {book.author && <span className="text-gray-500"> by {book.author}</span>}
              </p>
            )}
            
            <div className="grid grid-cols-2 gap-4 text-sm">
              <div>
                <span className="text-gray-600">Classification:</span>
                <span className="ml-2 font-medium text-gray-900">{validationStatus.type}</span>
              </div>
              <div>
                <span className="text-gray-600">Pages:</span>
                <span className="ml-2 font-medium text-gray-900">{validationStatus.pageCount}</span>
              </div>
              <div>
                <span className="text-gray-600">OCR Required:</span>
                <span className="ml-2 font-medium text-gray-900">
                  {validationStatus.requiresOcr ? 'Yes' : 'No'}
                </span>
              </div>
            </div>

            {validationStatus.warnings.length > 0 && (
              <div className="mt-4 bg-yellow-50 rounded-lg p-3">
                <p className="text-sm font-medium text-yellow-800 mb-1">Warnings:</p>
                <ul className="text-sm text-yellow-700 list-disc list-inside">
                  {validationStatus.warnings.map((warning, i) => (
                    <li key={i}>{warning}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          <div className="flex space-x-4">
            <button
              onClick={handleReset}
              className="flex-1 bg-gray-100 text-gray-700 py-3 px-4 rounded-lg font-medium hover:bg-gray-200 transition-colors"
            >
              Upload Another
            </button>
            <button
              onClick={handleStartConversion}
              className="flex-1 bg-blue-600 text-white py-3 px-4 rounded-lg font-medium hover:bg-blue-700 transition-colors"
            >
              Start Conversion
            </button>
          </div>
        </div>
      )}

      {step === 'starting' && (
        <div className="bg-white rounded-lg shadow p-8 text-center">
          <div className="flex justify-center mb-4">
            <svg
              className="animate-spin h-12 w-12 text-blue-600"
              xmlns="http://www.w3.org/2000/svg"
              fill="none"
              viewBox="0 0 24 24"
            >
              <circle
                className="opacity-25"
                cx="12"
                cy="12"
                r="10"
                stroke="currentColor"
                strokeWidth="4"
              />
              <path
                className="opacity-75"
                fill="currentColor"
                d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
              />
            </svg>
          </div>
          <h2 className="text-lg font-medium text-gray-900 mb-2">Starting Conversion</h2>
          <p className="text-sm text-gray-600">
            Creating conversion job...
          </p>
        </div>
      )}

      {step === 'error' && (
        <div className="space-y-6">
          <div className="bg-red-50 border border-red-200 rounded-lg p-6">
            <div className="flex items-center space-x-3 mb-4">
              <svg className="h-8 w-8 text-red-500" fill="currentColor" viewBox="0 0 20 20">
                <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z" clipRule="evenodd" />
              </svg>
              <h2 className="text-lg font-medium text-red-800">Validation Failed</h2>
            </div>
            <p className="text-sm text-red-700">{error}</p>
          </div>

          <button
            onClick={handleReset}
            className="w-full bg-gray-100 text-gray-700 py-3 px-4 rounded-lg font-medium hover:bg-gray-200 transition-colors"
          >
            Try Again
          </button>
        </div>
      )}
    </div>
  );
}
