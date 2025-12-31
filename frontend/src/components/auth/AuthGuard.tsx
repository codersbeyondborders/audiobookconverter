import type { ReactNode } from 'react';
import { useAuth } from '../../contexts/AuthContext';
import { EmailVerificationBanner } from './EmailVerificationBanner';

interface AuthGuardProps {
  children: ReactNode;
  requireVerification?: boolean;
  fallback?: ReactNode;
  loadingFallback?: ReactNode;
}

/**
 * AuthGuard component for protecting routes that require authentication.
 * 
 * @param children - Content to render when authenticated
 * @param requireVerification - If true, also requires email verification
 * @param fallback - Content to render when not authenticated
 * @param loadingFallback - Content to render while checking auth state
 */
export function AuthGuard({
  children,
  requireVerification = false,
  fallback,
  loadingFallback,
}: AuthGuardProps) {
  const { user, loading } = useAuth();

  // Show loading state
  if (loading) {
    return (
      loadingFallback ?? (
        <div className="flex items-center justify-center min-h-[200px]">
          <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600" />
        </div>
      )
    );
  }

  // Not authenticated
  if (!user) {
    return fallback ?? (
      <div className="text-center py-12">
        <h2 className="text-xl font-semibold text-gray-900 mb-2">
          Sign in required
        </h2>
        <p className="text-gray-600">
          Please sign in to access this content.
        </p>
      </div>
    );
  }

  // Authenticated but email not verified (when verification is required)
  if (requireVerification && !user.emailVerified) {
    return (
      <div className="space-y-4">
        <EmailVerificationBanner />
        <div className="text-center py-8">
          <h2 className="text-xl font-semibold text-gray-900 mb-2">
            Email verification required
          </h2>
          <p className="text-gray-600">
            Please verify your email address to access this feature.
          </p>
        </div>
      </div>
    );
  }

  // Show verification banner if not verified (but not blocking)
  if (!requireVerification && user && !user.emailVerified) {
    return (
      <div className="space-y-4">
        <EmailVerificationBanner />
        {children}
      </div>
    );
  }

  // Authenticated (and verified if required)
  return <>{children}</>;
}
