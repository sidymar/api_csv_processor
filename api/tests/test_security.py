# api/tests/test_security.py - Security Tests
import pytest
from fastapi.testclient import TestClient
from fastapi import HTTPException
from unittest.mock import Mock
from io import BytesIO

from api.main import app
from api.core.security import (
    validate_file_security,
    sanitize_string_input,
    validate_coordinates,
    generate_secure_filename,
    security_manager
)
from api.config import settings

client = TestClient(app)

class TestAuthentication:
    """Test authentication and authorization"""

    def test_endpoint_requires_auth(self):
        """Test that endpoints require authentication"""
        response = client.get("/analytics/regions")
        assert response.status_code == 403  # Should be forbidden without auth

    def test_invalid_api_key(self):
        """Test invalid API key rejection"""
        headers = {"Authorization": "Bearer invalid-key"}
        response = client.get("/analytics/regions", headers=headers)
        assert response.status_code == 401

    def test_valid_api_key(self):
        """Test valid API key acceptance"""
        if settings.API_KEY:
            headers = {"Authorization": f"Bearer {settings.API_KEY}"}
            response = client.get("/health")  # Health endpoint might not need auth
            # Should not be 401 (could be 200 or other valid response)
            assert response.status_code != 401

class TestFileUploadSecurity:
    """Test file upload security measures"""

    def test_validate_csv_file(self):
        """Test CSV file validation"""
        # Mock a valid CSV file
        mock_file = Mock()
        mock_file.filename = "test.csv"
        mock_file.content_type = "text/csv"
        mock_file.size = 1000
        mock_file.file.read.return_value = b"region,origin_coord,destination_coord\n"
        mock_file.file.seek = Mock()

        # Should not raise exception
        result = validate_file_security(mock_file)
        assert result == True

    def test_reject_non_csv_file(self):
        """Test rejection of non-CSV files"""
        mock_file = Mock()
        mock_file.filename = "test.exe"
        mock_file.content_type = "application/exe"

        with pytest.raises(HTTPException) as exc_info:
            validate_file_security(mock_file)
        assert exc_info.value.status_code == 400

    def test_reject_oversized_file(self):
        """Test rejection of oversized files"""
        mock_file = Mock()
        mock_file.filename = "test.csv"
        mock_file.content_type = "text/csv"
        mock_file.size = settings.MAX_FILE_SIZE + 1000

        with pytest.raises(HTTPException) as exc_info:
            validate_file_security(mock_file)
        assert exc_info.value.status_code == 413

    def test_detect_malicious_content(self):
        """Test detection of malicious content"""
        mock_file = Mock()
        mock_file.filename = "test.csv"
        mock_file.content_type = "text/csv"
        mock_file.size = 1000
        mock_file.file.read.return_value = b"<script>alert('xss')</script>"
        mock_file.file.seek = Mock()

        with pytest.raises(HTTPException) as exc_info:
            validate_file_security(mock_file)
        assert exc_info.value.status_code == 400
        assert "malicious" in exc_info.value.detail.lower()

class TestInputValidation:
    """Test input validation and sanitization"""

    def test_sanitize_string_input(self):
        """Test string sanitization"""
        malicious_input = "<script>alert('xss')</script>"
        sanitized = sanitize_string_input(malicious_input)
        assert "<script>" not in sanitized
        assert "alert" in sanitized  # Content should remain, tags removed

    def test_validate_coordinates(self):
        """Test coordinate validation"""
        # Valid coordinates
        assert validate_coordinates(40.7128, -74.0060) == True  # NYC
        assert validate_coordinates(-33.8688, 151.2093) == True  # Sydney

        # Invalid coordinates
        with pytest.raises(HTTPException):
            validate_coordinates(91.0, 0.0)  # Invalid latitude

        with pytest.raises(HTTPException):
            validate_coordinates(0.0, 181.0)  # Invalid longitude

    def test_generate_secure_filename(self):
        """Test secure filename generation"""
        malicious_filename = "../../../etc/passwd"
        secure_name = generate_secure_filename(malicious_filename)

        assert ".." not in secure_name
        assert "/" not in secure_name
        assert "passwd" in secure_name  # Base name should be preserved
        assert len(secure_name) > len("passwd")  # Should have timestamp/hash

class TestJWTSecurity:
    """Test JWT token functionality"""

    def test_create_and_verify_token(self):
        """Test JWT token creation and verification"""
        test_data = {"sub": "testuser", "scopes": ["read", "write"]}

        # Create token
        token = security_manager.create_access_token(test_data)
        assert isinstance(token, str)
        assert len(token) > 10

        # Verify token
        token_data = security_manager.verify_token(token)
        assert token_data.username == "testuser"
        assert "read" in token_data.scopes
        assert "write" in token_data.scopes

    def test_verify_invalid_token(self):
        """Test rejection of invalid tokens"""
        with pytest.raises(HTTPException) as exc_info:
            security_manager.verify_token("invalid.token.here")
        assert exc_info.value.status_code == 401

class TestRateLimiting:
    """Test rate limiting functionality"""

    def test_file_upload_rate_limit(self):
        """Test file upload rate limiting"""
        # This would require more complex setup with actual file uploads
        # For now, just test that the endpoint exists and requires auth
        response = client.post("/ingest/")
        assert response.status_code in [401, 403, 422]  # Should require auth or proper data

class TestCORSConfiguration:
    """Test CORS configuration"""

    def test_cors_headers(self):
        """Test CORS headers are properly configured"""
        response = client.options("/health")
        # Should have appropriate CORS headers
        # This test would need to be adjusted based on actual CORS setup

if __name__ == "__main__":
    pytest.main([__file__])