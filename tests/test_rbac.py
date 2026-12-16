from uuid import uuid4

from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models import User
from app.security import hash_password

client = TestClient(app)


def _create_test_user(email: str, password: str, role: str) -> User:
    db = SessionLocal()
    try:
        user = User(
            email=email,
            password_hash=hash_password(password),
            role=role,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user
    finally:
        db.close()


def _delete_test_users(emails: list[str]) -> None:
    db = SessionLocal()
    try:
        for email in emails:
            user = db.query(User).filter(User.email == email).first()
            if user:
                db.delete(user)
        db.commit()
    finally:
        db.close()


def _login(email: str, password: str) -> str:
    response = client.post(
        "/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def test_unauthenticated_requests_return_401():
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/users").status_code == 401
    assert (
        client.get("/auth/users", headers={"Authorization": "Basic abc"}).status_code
        == 401
    )
    assert (
        client.get("/auth/users", headers={"Authorization": "Bearer bad.jwt"}).status_code
        == 401
    )


def test_reviewer_and_admin_permissions():
    reviewer_email = f"reviewer_{uuid4().hex[:10]}@example.com"
    admin_email = f"admin_{uuid4().hex[:10]}@example.com"
    password = "StrongPassword123!"

    try:
        # Reviewer created through public /auth/register
        reg_res = client.post(
            "/auth/register",
            json={"email": reviewer_email, "password": password},
        )
        assert reg_res.status_code == 201
        assert reg_res.json()["role"] == "reviewer"

        # Admin created for RBAC test
        _create_test_user(admin_email, password, role="admin")

        reviewer_token = _login(reviewer_email, password)
        admin_token = _login(admin_email, password)

        # Both reviewer and admin can access authenticated endpoint /auth/me
        rev_me = client.get(
            "/auth/me", headers={"Authorization": f"Bearer {reviewer_token}"}
        )
        assert rev_me.status_code == 200
        assert rev_me.json()["role"] == "reviewer"

        adm_me = client.get(
            "/auth/me", headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert adm_me.status_code == 200
        assert adm_me.json()["role"] == "admin"

        # Reviewer is forbidden (403) from admin-only endpoint /auth/users
        rev_users = client.get(
            "/auth/users", headers={"Authorization": f"Bearer {reviewer_token}"}
        )
        assert rev_users.status_code == 403

        # Admin is allowed (200) on admin-only endpoint /auth/users
        adm_users = client.get(
            "/auth/users", headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert adm_users.status_code == 200
        returned_emails = {u["email"] for u in adm_users.json()}
        assert reviewer_email in returned_emails
        assert admin_email in returned_emails
    finally:
        _delete_test_users([reviewer_email, admin_email])
