import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.passwords import hash_password
from app.main import app
from app.models.entities import User, UserCredential


@pytest.fixture
def client(isolated_database, monkeypatch):
    monkeypatch.setattr(settings, "AUTH_JWT_SECRET", "test-signing-secret-that-is-long-enough")
    with TestClient(app) as test_client:
        yield test_client


def test_public_signup_creates_only_an_analyst_and_does_not_issue_a_session(client, isolated_database):
    response = client.post(
        "/api/auth/signup",
        json={
            "email": "analyst@example.test",
            "password": "a-strong-password-123",
            "full_name": "Test Analyst",
            "role": "admin",
        },
    )

    assert response.status_code == 422

    response = client.post(
        "/api/auth/signup",
        json={
            "email": "analyst@example.test",
            "password": "a-strong-password-123",
            "full_name": "Test Analyst",
        },
    )
    assert response.status_code == 201
    assert response.json()["role"] == "analyst"
    assert "password" not in response.json()
    assert "set-cookie" not in response.headers

    with isolated_database() as db:
        user = db.query(User).filter(User.email == "analyst@example.test").one()
        credential = db.query(UserCredential).filter(UserCredential.user_id == user.id).one()
        assert user.role == "analyst"
        assert credential.password_hash != "a-strong-password-123"


def test_login_uses_http_only_cookie_and_logout_revokes_the_session(client):
    signup = client.post(
        "/api/auth/signup",
        json={"email": "analyst@example.test", "password": "a-strong-password-123"},
    )
    assert signup.status_code == 201

    response = client.post(
        "/api/auth/login",
        json={"email": "analyst@example.test", "password": "a-strong-password-123"},
    )
    assert response.status_code == 200
    assert response.json()["role"] == "analyst"
    assert "access_token" not in response.json()
    assert "lexaudit_session=" in response.headers["set-cookie"]
    assert "httponly" in response.headers["set-cookie"].lower()
    assert client.get("/api/auth/me").status_code == 200

    logout_response = client.post("/api/auth/logout")
    assert logout_response.status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_invalid_credentials_and_missing_session_are_rejected(client):
    assert client.get("/api/reviews/audits").status_code == 401
    response = client.post(
        "/api/auth/login",
        json={"email": "unknown@example.test", "password": "wrong-password"},
    )
    assert response.status_code == 401


def test_reviewer_authentication_uses_database_role_not_client_input(client, isolated_database):
    with isolated_database() as db:
        reviewer = User(
            email="reviewer@example.test",
            role="reviewer",
            is_active=True,
        )
        db.add(reviewer)
        db.flush()
        db.add(UserCredential(
            user_id=reviewer.id,
            password_hash=hash_password("reviewer-password-123"),
        ))
        db.commit()

    response = client.post(
        "/api/auth/login",
        json={"email": "reviewer@example.test", "password": "reviewer-password-123"},
    )
    assert response.status_code == 200
    assert response.json()["role"] == "reviewer"
    assert client.get("/api/reviews/audits").status_code == 200
