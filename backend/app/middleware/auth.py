"""Firebase Authentication middleware for FastAPI."""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

import firebase_admin
from firebase_admin import auth as firebase_auth, credentials

from app.config import settings


# Initialize Firebase Admin SDK (singleton)
_firebase_app = None


def get_firebase_app():
    """Get or initialize Firebase Admin SDK app."""
    global _firebase_app
    if _firebase_app is None:
        if settings.firebase_credentials_path:
            cred = credentials.Certificate(settings.firebase_credentials_path)
        else:
            # Use Application Default Credentials
            cred = credentials.ApplicationDefault()
        
        _firebase_app = firebase_admin.initialize_app(
            cred,
            {"projectId": settings.firebase_project_id}
        )
    return _firebase_app


@dataclass
class UserContext:
    """Authenticated user context extracted from Firebase token."""
    
    uid: str
    email: str | None
    email_verified: bool
    
    @property
    def is_verified(self) -> bool:
        """Check if user's email is verified."""
        return self.email_verified


# HTTP Bearer security scheme
security = HTTPBearer(auto_error=False)


async def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(security)],
) -> UserContext:
    """
    Validate Firebase ID token and extract user context.
    
    Returns UserContext with uid and verification status.
    Raises 401 for missing, invalid, or expired tokens.
    """
    # Ensure Firebase is initialized
    get_firebase_app()
    
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail={
                "code": "auth/token-missing",
                "message": "Authorization header is required",
            },
        )
    
    token = credentials.credentials
    
    try:
        # Verify the Firebase ID token
        decoded_token = firebase_auth.verify_id_token(token)
        
        return UserContext(
            uid=decoded_token["uid"],
            email=decoded_token.get("email"),
            email_verified=decoded_token.get("email_verified", False),
        )
    except firebase_auth.ExpiredIdTokenError:
        raise HTTPException(
            status_code=401,
            detail={
                "code": "auth/token-expired",
                "message": "Token has expired. Please sign in again.",
            },
        )
    except firebase_auth.RevokedIdTokenError:
        raise HTTPException(
            status_code=401,
            detail={
                "code": "auth/token-revoked",
                "message": "Token has been revoked. Please sign in again.",
            },
        )
    except firebase_auth.InvalidIdTokenError:
        raise HTTPException(
            status_code=401,
            detail={
                "code": "auth/token-invalid",
                "message": "Invalid authentication token",
            },
        )
    except Exception:
        raise HTTPException(
            status_code=401,
            detail={
                "code": "auth/token-invalid",
                "message": "Could not validate authentication token",
            },
        )


async def get_optional_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(security)],
) -> UserContext | None:
    """
    Optionally validate Firebase ID token if provided.
    
    Returns UserContext if valid token provided, None otherwise.
    Does not raise errors for missing tokens.
    """
    if credentials is None:
        return None
    
    # Ensure Firebase is initialized
    get_firebase_app()
    
    token = credentials.credentials
    
    try:
        # Verify the Firebase ID token
        decoded_token = firebase_auth.verify_id_token(token)
        
        return UserContext(
            uid=decoded_token["uid"],
            email=decoded_token.get("email"),
            email_verified=decoded_token.get("email_verified", False),
        )
    except Exception:
        # For optional auth, we just return None on any error
        return None


async def get_verified_user(
    user: Annotated[UserContext, Depends(get_current_user)],
) -> UserContext:
    """
    Get current user and require email verification.
    
    Returns UserContext for verified users.
    Raises 403 for unverified users.
    """
    if not user.is_verified:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "auth/email-unverified",
                "message": "Email verification required. Please verify your email to access this feature.",
            },
        )
    return user


# Type aliases for dependency injection
CurrentUser = Annotated[UserContext, Depends(get_current_user)]
VerifiedUser = Annotated[UserContext, Depends(get_verified_user)]
OptionalUser = Annotated[UserContext | None, Depends(get_optional_user)]
