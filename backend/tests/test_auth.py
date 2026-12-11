from fastapi.testclient import TestClient


def test_register_login_and_me(client: TestClient) -> None:
    reg = client.post(
        "/api/auth/register",
        json={"email": "creator@example.com", "password": "strong-password-123", "name": "Creator"},
    )
    assert reg.status_code == 201
    reg_body = reg.json()
    assert reg_body["access_token"]
    assert reg_body["token_type"] == "bearer"
    assert reg_body["user"]["email"] == "creator@example.com"

    # Duplicate registration fails with 409
    dup = client.post(
        "/api/auth/register",
        json={"email": "creator@example.com", "password": "strong-password-123"},
    )
    assert dup.status_code == 409

    # Login succeeds
    login = client.post(
        "/api/auth/login",
        json={"email": "creator@example.com", "password": "strong-password-123"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]

    # /me succeeds with Bearer token
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "creator@example.com"


def test_login_invalid_credentials_and_missing_token(client: TestClient) -> None:
    client.post(
        "/api/auth/register",
        json={"email": "user@example.com", "password": "correct-password"},
    )

    bad_login = client.post(
        "/api/auth/login",
        json={"email": "user@example.com", "password": "wrong-password"},
    )
    assert bad_login.status_code == 401

    unauth_me = client.get("/api/auth/me")
    assert unauth_me.status_code == 401

    bad_token_me = client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert bad_token_me.status_code == 401
