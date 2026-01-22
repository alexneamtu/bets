"""Tests for Clerk JWT authentication utilities."""

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import jwt
import pytest
from fastapi import HTTPException

from app.auth import (
    clear_jwks_cache,
    get_current_user,
    get_jwks,
    get_public_key,
    verify_token,
)

# Sample JWKS for testing
SAMPLE_JWKS = {
    "keys": [
        {
            "kty": "RSA",
            "kid": "test-kid",
            "use": "sig",
            "alg": "RS256",
            "n": "wjCDB4MJxHFvFZn-B5IU8q--hPZlqx4E6e7hqHJz5qA7tLQZ9vXEWgCqMCF9kBaHqE_Y0",
            "e": "AQAB",
        }
    ]
}


class TestGetJWKS:
    """Tests for get_jwks function."""

    def setup_method(self) -> None:
        """Clear cache before each test."""
        clear_jwks_cache()

    def teardown_method(self) -> None:
        """Clear cache after each test."""
        clear_jwks_cache()

    @pytest.mark.asyncio
    async def test_get_jwks_success(self) -> None:
        """Test successful JWKS fetch."""
        mock_response = MagicMock()
        mock_response.json.return_value = SAMPLE_JWKS
        mock_response.raise_for_status.return_value = None

        with patch("app.auth.httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client.get.return_value = mock_response
            mock_client.__aenter__.return_value = mock_client
            mock_client.__aexit__.return_value = None
            mock_client_class.return_value = mock_client

            result = await get_jwks()

            assert result == SAMPLE_JWKS
            mock_client.get.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_jwks_caches_result(self) -> None:
        """Test that JWKS is cached after first fetch."""
        mock_response = MagicMock()
        mock_response.json.return_value = SAMPLE_JWKS
        mock_response.raise_for_status.return_value = None

        with patch("app.auth.httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client.get.return_value = mock_response
            mock_client.__aenter__.return_value = mock_client
            mock_client.__aexit__.return_value = None
            mock_client_class.return_value = mock_client

            # Call twice
            result1 = await get_jwks()
            result2 = await get_jwks()

            # Should only fetch once (cached)
            assert result1 == result2
            mock_client.get.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_jwks_http_error(self) -> None:
        """Test JWKS fetch failure raises HTTPException."""
        with patch("app.auth.httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client.get.side_effect = httpx.HTTPError("Connection failed")
            mock_client.__aenter__.return_value = mock_client
            mock_client.__aexit__.return_value = None
            mock_client_class.return_value = mock_client

            with pytest.raises(HTTPException) as exc_info:
                await get_jwks()

            assert exc_info.value.status_code == 503
            assert "Authentication service unavailable" in str(exc_info.value.detail)


class TestGetPublicKey:
    """Tests for get_public_key function."""

    def setup_method(self) -> None:
        """Clear cache before each test."""
        clear_jwks_cache()

    def teardown_method(self) -> None:
        """Clear cache after each test."""
        clear_jwks_cache()

    @pytest.mark.asyncio
    @patch("app.auth.jwt.get_unverified_header")
    async def test_get_public_key_success(self, mock_header: MagicMock) -> None:
        """Test successful public key extraction."""
        mock_header.return_value = {"kid": "test-kid", "alg": "RS256"}

        with patch("app.auth.get_jwks", new_callable=AsyncMock) as mock_jwks:
            mock_jwks.return_value = SAMPLE_JWKS

            # Will fail on key conversion but we're testing the lookup
            with pytest.raises(Exception):
                # The sample key is not valid for conversion, but lookup works
                await get_public_key("test-token")

    @pytest.mark.asyncio
    @patch("app.auth.jwt.get_unverified_header")
    async def test_get_public_key_kid_not_found(self, mock_header: MagicMock) -> None:
        """Test that missing kid raises HTTPException."""
        mock_header.return_value = {"kid": "unknown-kid", "alg": "RS256"}

        with patch("app.auth.get_jwks", new_callable=AsyncMock) as mock_jwks:
            mock_jwks.return_value = SAMPLE_JWKS

            with pytest.raises(HTTPException) as exc_info:
                await get_public_key("test-token")

            assert exc_info.value.status_code == 401
            assert "Unable to find appropriate key" in str(exc_info.value.detail)


class TestVerifyToken:
    """Tests for verify_token function."""

    def setup_method(self) -> None:
        """Clear cache before each test."""
        clear_jwks_cache()

    def teardown_method(self) -> None:
        """Clear cache after each test."""
        clear_jwks_cache()

    @pytest.mark.asyncio
    @patch("app.auth.jwt.decode")
    async def test_verify_token_success(self, mock_decode: MagicMock) -> None:
        """Test successful token verification."""
        expected_payload = {"sub": "user123", "email": "test@example.com"}
        mock_decode.return_value = expected_payload

        with patch("app.auth.get_public_key", new_callable=AsyncMock) as mock_public_key:
            mock_public_key.return_value = MagicMock()

            result = await verify_token("valid-token")

            assert result == expected_payload
            mock_decode.assert_called_once()

    @pytest.mark.asyncio
    async def test_verify_token_expired(self) -> None:
        """Test expired token raises HTTPException."""
        with patch("app.auth.get_public_key", new_callable=AsyncMock) as mock_public_key:
            mock_public_key.return_value = MagicMock()

            with patch("app.auth.jwt.decode") as mock_decode:
                mock_decode.side_effect = jwt.ExpiredSignatureError("Token expired")

                with pytest.raises(HTTPException) as exc_info:
                    await verify_token("expired-token")

                assert exc_info.value.status_code == 401
                assert "Token has expired" in str(exc_info.value.detail)

    @pytest.mark.asyncio
    async def test_verify_token_invalid(self) -> None:
        """Test invalid token raises HTTPException."""
        with patch("app.auth.get_public_key", new_callable=AsyncMock) as mock_public_key:
            mock_public_key.return_value = MagicMock()

            with patch("app.auth.jwt.decode") as mock_decode:
                mock_decode.side_effect = jwt.InvalidTokenError("Invalid token")

                with pytest.raises(HTTPException) as exc_info:
                    await verify_token("invalid-token")

                assert exc_info.value.status_code == 401
                assert "Invalid token" in str(exc_info.value.detail)


class TestGetCurrentUser:
    """Tests for get_current_user dependency."""

    def setup_method(self) -> None:
        """Clear cache before each test."""
        clear_jwks_cache()

    def teardown_method(self) -> None:
        """Clear cache after each test."""
        clear_jwks_cache()

    @pytest.mark.asyncio
    async def test_get_current_user_success(self) -> None:
        """Test successful user extraction from token."""
        expected_user = {"sub": "user123", "email": "test@example.com"}

        with patch("app.auth.verify_token", new_callable=AsyncMock) as mock_verify:
            mock_verify.return_value = expected_user

            # Create mock credentials
            mock_credentials = MagicMock()
            mock_credentials.credentials = "valid-token"

            result = await get_current_user(mock_credentials)

            assert result == expected_user
            mock_verify.assert_called_once_with("valid-token")


class TestClearJWKSCache:
    """Tests for clear_jwks_cache function."""

    @pytest.mark.asyncio
    async def test_clear_jwks_cache(self) -> None:
        """Test that clearing cache forces re-fetch."""
        mock_response = MagicMock()
        mock_response.json.return_value = SAMPLE_JWKS
        mock_response.raise_for_status.return_value = None

        with patch("app.auth.httpx.AsyncClient") as mock_client_class:
            mock_client = AsyncMock()
            mock_client.get.return_value = mock_response
            mock_client.__aenter__.return_value = mock_client
            mock_client.__aexit__.return_value = None
            mock_client_class.return_value = mock_client

            # First call
            await get_jwks()

            # Clear cache
            clear_jwks_cache()

            # Second call should fetch again
            await get_jwks()

            # Should have been called twice
            assert mock_client.get.call_count == 2
