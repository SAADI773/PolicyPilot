from uuid import uuid4

from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models import User

client = TestClient(app)


def _delete_test_user(email: str) -> None:
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).first()
        if user:
            db.delete(user)
            db.commit()
    finally:
        db.close()


def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}


def test_register_login_and_me_flow():
    test_email = f"test_{uuid4().hex[:12]}@example.com"
    test_password = "StrongPassword123!"

    try:
        # 1. Register still works and assigns default role 'reviewer'
        reg_res = client.post(
            "/auth/register",
            json={"email": test_email, "password": test_password},
        )
        assert reg_res.status_code == 201
        reg_data = reg_res.json()
        assert reg_data["email"] == test_email
        assert reg_data["role"] == "reviewer"
        assert "id" in reg_data

        # 2. Login succeeds and returns JWT bearer token
        login_res = client.post(
            "/auth/login",
            json={"email": test_email, "password": test_password},
        )
        assert login_res.status_code == 200
        login_data = login_res.json()
        assert login_data["token_type"] == "bearer"
        assert login_data["access_token"]
        assert login_data["user"]["email"] == test_email
        assert login_data["user"]["role"] == "reviewer"

        token = login_data["access_token"]

        # 3. /auth/me succeeds with valid token
        me_res = client.get(
            "/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert me_res.status_code == 200
        me_data = me_res.json()
        assert me_data["id"] == reg_data["id"]
        assert me_data["email"] == test_email
        assert me_data["role"] == "reviewer"

        # 4. Wrong password fails with 401
        bad_pw_res = client.post(
            "/auth/login",
            json={"email": test_email, "password": "WrongPassword!"},
        )
        assert bad_pw_res.status_code == 401

        # 5. Unknown email fails with 401
        bad_email_res = client.post(
            "/auth/login",
            json={"email": "nobody@example.com", "password": test_password},
        )
        assert bad_email_res.status_code == 401

        # 6. /auth/me without token fails with 401
        no_auth_res = client.get("/auth/me")
        assert no_auth_res.status_code == 401

        # 7. /auth/me with invalid token fails with 401
        bad_auth_res = client.get(
            "/auth/me",
            headers={"Authorization": "Bearer invalid.token.value"},
        )
        assert bad_auth_res.status_code == 401
    finally:
        _delete_test_user(test_email)
