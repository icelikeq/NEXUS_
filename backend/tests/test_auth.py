"""
Tests for /api/auth/* endpoints.

Strategy
--------
All Supabase client calls are mocked so that tests run entirely offline
without needing real credentials or network access.  Each test patches the
module-level `supabase` singleton inside `auth.py` using `unittest.mock`.

Run with:
    pytest backend/tests/test_auth.py -v
"""

from unittest.mock import MagicMock, patch, PropertyMock
from fastapi.testclient import TestClient

# ---------------------------------------------------------------------------
# App import — set dummy env vars before the app loads so config validation
# doesn't blow up in CI where .env may not exist.
# ---------------------------------------------------------------------------
import os
os.environ.setdefault("SUPABASE_URL", "https://test.supabase.co")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key")
os.environ.setdefault("SUPABASE_ANON_KEY", "test-anon-key")
os.environ.setdefault("DATABASE_URL", "sqlite:///./test.db")

from app.main import app  # noqa: E402  (must be after env setup)

client = TestClient(app)

# ---------------------------------------------------------------------------
# Helpers – build realistic mock Supabase response objects
# ---------------------------------------------------------------------------

def _mock_user(uid="user-123", email="test@example.com"):
    user = MagicMock()
    user.id = uid
    user.email = email
    user.email_confirmed_at = "2026-01-01T00:00:00"
    user.created_at = "2026-01-01T00:00:00"
    return user


def _mock_session(access="access-token-abc", refresh="refresh-token-xyz", expires=3600):
    session = MagicMock()
    session.access_token = access
    session.refresh_token = refresh
    session.expires_in = expires
    return session


def _mock_auth_response(user=None, session=None):
    resp = MagicMock()
    resp.user = user
    resp.session = session
    return resp


# ---------------------------------------------------------------------------
# POST /api/auth/signup
# ---------------------------------------------------------------------------

class TestSignup:

    def test_signup_email_confirmation_required(self):
        """When Supabase returns a user but no session, the response must
        indicate that email confirmation is required."""
        mock_resp = _mock_auth_response(user=_mock_user(), session=None)

        with patch("app.api.endpoints.auth.supabase") as mock_sb:
            mock_sb.auth.sign_up.return_value = mock_resp
            # Profile upsert chain: table().upsert().execute()
            mock_sb.table.return_value.upsert.return_value.execute.return_value = MagicMock()

            response = client.post(
                "/api/auth/signup",
                json={"email": "test@example.com", "password": "strongpass1"},
            )

        assert response.status_code == 201
        data = response.json()
        assert data["success"] is True
        assert data["email_confirmation_required"] is True
        assert "access_token" not in data

    def test_signup_auto_confirm_returns_tokens(self):
        """When Supabase returns both user and session (auto-confirm on),
        the response must contain live tokens."""
        mock_resp = _mock_auth_response(user=_mock_user(), session=_mock_session())

        with patch("app.api.endpoints.auth.supabase") as mock_sb:
            mock_sb.auth.sign_up.return_value = mock_resp
            mock_sb.table.return_value.upsert.return_value.execute.return_value = MagicMock()

            response = client.post(
                "/api/auth/signup",
                json={"email": "test@example.com", "password": "strongpass1"},
            )

        assert response.status_code == 201
        data = response.json()
        assert data["success"] is True
        assert data["email_confirmation_required"] is False
        assert data["access_token"] == "access-token-abc"
        assert data["refresh_token"] == "refresh-token-xyz"

    def test_signup_weak_password_rejected(self):
        """Passwords shorter than 8 characters must be rejected by Pydantic
        before hitting the Supabase client."""
        response = client.post(
            "/api/auth/signup",
            json={"email": "test@example.com", "password": "short"},
        )
        assert response.status_code == 422  # Pydantic validation error

    def test_signup_invalid_email_rejected(self):
        response = client.post(
            "/api/auth/signup",
            json={"email": "not-an-email", "password": "strongpass1"},
        )
        assert response.status_code == 422

    def test_signup_already_registered(self):
        """When Supabase raises AuthApiError('User already registered'),
        the endpoint should return 400."""
        from gotrue.errors import AuthApiError

        with patch("app.api.endpoints.auth.supabase") as mock_sb:
            mock_sb.auth.sign_up.side_effect = AuthApiError("User already registered", 400)

            response = client.post(
                "/api/auth/signup",
                json={"email": "existing@example.com", "password": "strongpass1"},
            )

        assert response.status_code == 400
        assert "already registered" in response.json()["detail"].lower()


# ---------------------------------------------------------------------------
# POST /api/auth/login
# ---------------------------------------------------------------------------

class TestLogin:

    def test_login_success_returns_tokens_and_profile(self):
        user = _mock_user()
        session = _mock_session()
        mock_resp = _mock_auth_response(user=user, session=session)

        profile_row = {
            "full_name": "Test User",
            "current_role": "Engineer",
            "target_role": "Staff Engineer",
            "industry": "SaaS",
            "onboarding_completed": True,
        }

        with patch("app.api.endpoints.auth.supabase") as mock_sb:
            mock_sb.auth.sign_in_with_password.return_value = mock_resp
            # Chain: .table().select().eq().maybe_single().execute()
            mock_sb.table.return_value \
                .select.return_value \
                .eq.return_value \
                .maybe_single.return_value \
                .execute.return_value.data = profile_row

            response = client.post(
                "/api/auth/login",
                json={"email": "test@example.com", "password": "strongpass1"},
            )

        assert response.status_code == 200
        data = response.json()
        assert data["access_token"] == "access-token-abc"
        assert data["refresh_token"] == "refresh-token-xyz"
        assert data["user"]["email"] == "test@example.com"
        assert data["user"]["full_name"] == "Test User"
        assert data["user"]["onboarding_completed"] is True

    def test_login_wrong_credentials_returns_401(self):
        from gotrue.errors import AuthApiError

        with patch("app.api.endpoints.auth.supabase") as mock_sb:
            mock_sb.auth.sign_in_with_password.side_effect = AuthApiError(
                "Invalid login credentials", 400
            )

            response = client.post(
                "/api/auth/login",
                json={"email": "test@example.com", "password": "wrongpassword"},
            )

        assert response.status_code == 401
        assert "invalid email or password" in response.json()["detail"].lower()

    def test_login_missing_fields_rejected(self):
        response = client.post("/api/auth/login", json={"email": "test@example.com"})
        assert response.status_code == 422


# ---------------------------------------------------------------------------
# POST /api/auth/logout
# ---------------------------------------------------------------------------

class TestLogout:

    def test_logout_success(self):
        with patch("app.api.endpoints.auth.supabase") as mock_sb:
            mock_sb.auth.sign_out.return_value = None

            response = client.post(
                "/api/auth/logout",
                headers={"Authorization": "Bearer access-token-abc"},
            )

        assert response.status_code == 200
        assert response.json()["success"] is True

    def test_logout_without_token_returns_401(self):
        response = client.post("/api/auth/logout")
        assert response.status_code == 401


# ---------------------------------------------------------------------------
# POST /api/auth/refresh
# ---------------------------------------------------------------------------

class TestRefresh:

    def test_refresh_returns_new_tokens(self):
        new_session = _mock_session(access="new-access-token", refresh="new-refresh-token")
        mock_resp = _mock_auth_response(session=new_session)

        with patch("app.api.endpoints.auth.supabase") as mock_sb:
            mock_sb.auth.refresh_session.return_value = mock_resp

            response = client.post(
                "/api/auth/refresh",
                json={"refresh_token": "old-refresh-token"},
            )

        assert response.status_code == 200
        data = response.json()
        assert data["access_token"] == "new-access-token"
        assert data["refresh_token"] == "new-refresh-token"

    def test_refresh_with_invalid_token_returns_401(self):
        from gotrue.errors import AuthApiError

        with patch("app.api.endpoints.auth.supabase") as mock_sb:
            mock_sb.auth.refresh_session.side_effect = AuthApiError(
                "Invalid refresh token", 400
            )

            response = client.post(
                "/api/auth/refresh",
                json={"refresh_token": "expired-token"},
            )

        assert response.status_code == 401


# ---------------------------------------------------------------------------
# GET /api/auth/me
# ---------------------------------------------------------------------------

class TestGetMe:

    def test_me_returns_profile_for_authenticated_user(self):
        user = _mock_user()
        profile_row = {
            "full_name": "Test User",
            "current_role": "Engineer",
            "target_role": "Staff Engineer",
            "industry": "SaaS",
            "onboarding_completed": True,
            "selected_goals": ["Productivity"],
            "skills": [],
        }

        with patch("app.api.endpoints.auth.supabase") as mock_sb:
            # get_current_user dependency
            mock_sb.auth.get_user.return_value = _mock_auth_response(user=user)
            # profile fetch
            mock_sb.table.return_value \
                .select.return_value \
                .eq.return_value \
                .maybe_single.return_value \
                .execute.return_value.data = profile_row

            response = client.get(
                "/api/auth/me",
                headers={"Authorization": "Bearer access-token-abc"},
            )

        assert response.status_code == 200
        data = response.json()
        assert data["email"] == "test@example.com"
        assert data["full_name"] == "Test User"
        assert data["onboarding_completed"] is True

    def test_me_without_token_returns_401(self):
        response = client.get("/api/auth/me")
        assert response.status_code == 401

    def test_me_with_invalid_token_returns_401(self):
        from gotrue.errors import AuthApiError

        with patch("app.api.endpoints.auth.supabase") as mock_sb:
            mock_sb.auth.get_user.side_effect = AuthApiError("Invalid token", 401)

            response = client.get(
                "/api/auth/me",
                headers={"Authorization": "Bearer bad-token"},
            )

        assert response.status_code == 401
