import os
import secrets
from typing import List
from pydantic_settings import BaseSettings
from pydantic import validator

class Settings(BaseSettings):
    """Configuration settings for the application

    Args:
        DATABASE_URL (str): The database URL.
        REDIS_HOST (str): The Redis host.
        REDIS_PORT (int): The Redis port.
    """

    # Database Configuration
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "postgresql://trips_user:trips_password@localhost:5432/trips_db"
    )

    # Redis Configuration
    REDIS_HOST: str = os.getenv("REDIS_HOST", "localhost")
    REDIS_PORT: int = int(os.getenv("REDIS_PORT", "6379"))
    REDIS_PASSWORD: str = os.getenv("REDIS_PASSWORD", "")

    # Application Configuration
    APP_HOST: str = os.getenv("APP_HOST", "0.0.0.0")
    APP_PORT: int = int(os.getenv("APP_PORT", "8000"))
    DEBUG: bool = os.getenv("DEBUG", "False").lower() == "true"

    # Performance Configuration
    DEFAULT_CHUNK_SIZE: int = int(os.getenv("DEFAULT_CHUNK_SIZE", "10000"))
    MAX_WORKERS: int = int(os.getenv("MAX_WORKERS", "4"))

    # Security Configuration
    API_KEY: str = os.getenv("API_KEY", "")
    JWT_SECRET_KEY: str = os.getenv("JWT_SECRET_KEY", secrets.token_urlsafe(32))
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRATION_HOURS: int = int(os.getenv("JWT_EXPIRATION_HOURS", "24"))

    # Rate Limiting
    RATE_LIMIT_PER_MINUTE: int = int(os.getenv("RATE_LIMIT_PER_MINUTE", "60"))
    UPLOAD_RATE_LIMIT_PER_HOUR: int = int(os.getenv("UPLOAD_RATE_LIMIT_PER_HOUR", "10"))

    # CORS Configuration (More Secure)
    CORS_ORIGINS: str = "http://localhost:3000"
    CORS_ALLOW_CREDENTIALS: bool = True
    CORS_ALLOW_METHODS: List[str] = ["GET", "POST", "PUT", "DELETE"]
    CORS_ALLOW_HEADERS: List[str] = ["Authorization", "Content-Type"]

    # File Upload Security
    MAX_FILE_SIZE: int = int(os.getenv("MAX_FILE_SIZE", "100")) * 1024 * 1024  # 100MB
    ALLOWED_FILE_TYPES: List[str] = ["csv"]
    ALLOWED_MIME_TYPES: List[str] = ["text/csv", "application/csv"]
    SCAN_UPLOADED_FILES: bool = os.getenv("SCAN_UPLOADED_FILES", "true").lower() == "true"

    # Input Validation Limits
    MAX_REGION_LENGTH: int = 100
    MAX_DATASOURCE_LENGTH: int = 100
    MIN_COORDINATE: float = -180.0
    MAX_COORDINATE: float = 180.0

    # S3 Configuration (if using AWS)
    S3_BUCKET_UPLOADS: str = os.getenv("S3_BUCKET_UPLOADS", "")
    S3_BUCKET_BACKUPS: str = os.getenv("S3_BUCKET_BACKUPS", "")
    AWS_REGION: str = os.getenv("AWS_REGION", "us-east-1")

    @validator('API_KEY')
    def validate_api_key(cls, v):
        """Validate the API key

        Args:
            v (str): The API key.

        Returns:
            str: The API key.
        """
        if not v:
            print("WARNING: API_KEY not set. API will be unsecured!")
        elif len(v) < 32:
            print("WARNING: API_KEY is too short. Use at least 32 characters.")
        return v

    @validator('CORS_ORIGINS')
    def validate_cors_origins(cls, v):
        """Validate the CORS origins

        Args:
            v (str): The CORS origins.

        Returns:
            str: The CORS origins.
        """
        if not v or not isinstance(v, str):
            raise ValueError('CORS_ORIGINS must be a non-empty string')

        # Split and validate
        origins = [origin.strip() for origin in v.split(',')]
        if "*" in origins and len(origins) > 1:
            raise ValueError("CORS_ORIGINS cannot contain '*' with other origins")
        return v

    def get_cors_origins_list(self) -> List[str]:
        """Convert CORS_ORIGINS string to list

        Returns:
            List[str]: The CORS origins list.
        """
        return [origin.strip() for origin in self.CORS_ORIGINS.split(',')]

    @validator('JWT_SECRET_KEY')
    def validate_jwt_secret(cls, v):
        """Validate the JWT secret key

        Args:
            v (str): The JWT secret key.

        Returns:
            str: The JWT secret key.
        """
        if len(v) < 32:
            raise ValueError("JWT_SECRET_KEY must be at least 32 characters long")
        return v

    class Config:
        env_file = ".env"
        case_sensitive = True

settings = Settings()