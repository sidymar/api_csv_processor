import os
import magic
import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List
from fastapi import HTTPException, Security, Depends, status, UploadFile
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import jwt
import logging
from pydantic import BaseModel

from api.config import settings

logger = logging.getLogger(__name__)

# Security scheme
security = HTTPBearer()

class TokenData(BaseModel):
    """Token data structure"""
    username: Optional[str] = None
    scopes: List[str] = []
    exp: Optional[datetime] = None

class SecurityManager:
    """Centralized security management"""

    def __init__(self):
        self.algorithm = settings.JWT_ALGORITHM
        self.secret_key = settings.JWT_SECRET_KEY

    def create_access_token(self, data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
        """Create JWT access token

        Args:
            data (Dict[str, Any]): The data to encode.
            expires_delta (Optional[timedelta]): The expiration time.

        Returns:
            str: The JWT access token.
        """
        to_encode = data.copy()
        if expires_delta:
            expire = datetime.utcnow() + expires_delta
        else:
            expire = datetime.utcnow() + timedelta(hours=settings.JWT_EXPIRATION_HOURS)

        to_encode["exp"] = expire
        return jwt.encode(to_encode, self.secret_key, algorithm=self.algorithm)

    def verify_token(self, token: str) -> TokenData:
        """Verify and decode JWT token

        Args:
            token (str): The JWT token to verify.

        Returns:
            TokenData: The token data.
        """
        try:
            payload = jwt.decode(token, self.secret_key, algorithms=[self.algorithm])
            username: str = payload.get("sub")
            scopes: List[str] = payload.get("scopes", [])
            exp: datetime = datetime.fromtimestamp(payload.get("exp", 0))

            if username is None:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid token",
                    headers={"WWW-Authenticate": "Bearer"},
                )

            return TokenData(username=username, scopes=scopes, exp=exp)

        except jwt.ExpiredSignatureError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token expired",
                headers={"WWW-Authenticate": "Bearer"},
            )
        except (jwt.InvalidTokenError, jwt.DecodeError, jwt.InvalidSignatureError):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token",
                headers={"WWW-Authenticate": "Bearer"},
            )

# Global security manager
security_manager = SecurityManager()

async def verify_api_key(credentials: HTTPAuthorizationCredentials = Security(security)) -> str:
    """Verify API key authentication

    Args:
        credentials (HTTPAuthorizationCredentials): The HTTP authorization credentials.

    Returns:
        str: The authentication status.
    """
    if not settings.API_KEY:
        logger.warning("API_KEY not configured - API is unsecured!")
        return "anonymous"

    if not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Simple API key validation (can be enhanced with hashing)
    if credentials.credentials != settings.API_KEY:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return "authenticated"

async def verify_jwt_token(credentials: HTTPAuthorizationCredentials = Security(security)) -> TokenData:
    """Verify JWT token authentication

    Args:
        credentials (HTTPAuthorizationCredentials): The HTTP authorization credentials.

    Returns:
        TokenData: The token data.
    """
    if not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return security_manager.verify_token(credentials.credentials)

def validate_file_security(file: UploadFile) -> bool:
    """Comprehensive file security validation

    Args:
        file (UploadFile): The file to validate.

    Returns:
        bool: True if the file is secure, False otherwise.
    """
    try:
        # Check file size
        if hasattr(file, 'size') and file.size > settings.MAX_FILE_SIZE:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File size exceeds maximum allowed ({settings.MAX_FILE_SIZE} bytes)"
            )

        # Check filename extension
        if not file.filename or not file.filename.lower().endswith('.csv'):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only CSV files are allowed"
            )

        # Check content type
        if file.content_type not in settings.ALLOWED_MIME_TYPES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid content type. Allowed: {settings.ALLOWED_MIME_TYPES}"
            )

        # Validate file content if scanning is enabled
        if settings.SCAN_UPLOADED_FILES:
            content_sample = file.file.read(1024)
            file.file.seek(0)  # Reset file pointer

            # Check for malicious patterns
            malicious_patterns = [
                b'<script',
                b'<?php',
                b'javascript:',
                b'<iframe',
                b'<object',
                b'<embed',
                b'eval(',
                b'exec(',
            ]

            content_lower = content_sample.lower()
            for pattern in malicious_patterns:
                if pattern in content_lower:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="File contains potentially malicious content"
                    )

            # Use python-magic if available for MIME type validation
            try:
                detected_mime = magic.from_buffer(content_sample, mime=True)
                if detected_mime not in settings.ALLOWED_MIME_TYPES and detected_mime != 'text/plain':
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"File content doesn't match expected type. Detected: {detected_mime}"
                    )
            except Exception as e:
                logger.warning(f"MIME type detection failed: {e}")

        return True

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"File validation error: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File validation failed"
        )

def sanitize_string_input(value: str, max_length: int = 100) -> str:
    """Sanitize string input to prevent injection attacks

    Args:
        value (str): The string to sanitize.
        max_length (int): The maximum length of the sanitized string.

    Returns:
        str: The sanitized string.
    """
    if not value:
        return ""

    # Remove potentially dangerous characters
    dangerous_chars = ['<', '>', '"', "'", '&', ';', '(', ')', '{', '}', '[', ']']
    sanitized = value
    for char in dangerous_chars:
        sanitized = sanitized.replace(char, '')

    # Truncate to max length
    sanitized = sanitized.strip()[:max_length]

    return sanitized

def validate_coordinates(lat: float, lon: float) -> bool:
    """Validate coordinate bounds

    Args:
        lat (float): The latitude to validate.
        lon (float): The longitude to validate.

    Returns:
        bool: True if the coordinates are valid, False otherwise.
    """
    if not (-90 <= lat <= 90):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid latitude: {lat}. Must be between -90 and 90"
        )

    if not (-180 <= lon <= 180):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid longitude: {lon}. Must be between -180 and 180"
        )

    return True

def generate_secure_filename(original_filename: str) -> str:
    """Generate secure filename to prevent directory traversal"""
    # Remove path components
    filename = os.path.basename(original_filename)

    # Remove potentially dangerous characters
    allowed_chars = set('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-_')
    sanitized = ''.join(c for c in filename if c in allowed_chars)

    # Add timestamp and hash for uniqueness
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    file_hash = hashlib.md5(original_filename.encode()).hexdigest()[:8]

    name, ext = os.path.splitext(sanitized)
    return f"{timestamp}_{file_hash}_{name}{ext}"

# Rate limiting decorator (basic implementation)
_rate_limit_cache: Dict[str, List[datetime]] = {}

def check_rate_limit(identifier: str, limit: int, window_minutes: int = 1) -> bool:
    """Basic rate limiting check"""
    now = datetime.utcnow()
    window_start = now - timedelta(minutes=window_minutes)

    # Clean old entries
    if identifier in _rate_limit_cache:
        _rate_limit_cache[identifier] = [
            timestamp for timestamp in _rate_limit_cache[identifier]
            if timestamp > window_start
        ]
    else:
        _rate_limit_cache[identifier] = []

    # Check limit
    if len(_rate_limit_cache[identifier]) >= limit:
        return False

    # Add current request
    _rate_limit_cache[identifier].append(now)
    return True

async def rate_limit_dependency(request) -> bool:
    """FastAPI dependency for rate limiting"""
    client_ip = request.client.host

    if not check_rate_limit(client_ip, settings.RATE_LIMIT_PER_MINUTE):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please try again later."
        )

    return True