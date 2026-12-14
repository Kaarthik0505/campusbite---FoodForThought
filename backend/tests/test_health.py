from app.core.security import hash_password
from app.models.enums import Role
from app.models.user import User


def test_health_checks_database(client) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_login_and_current_user(client, db) -> None:
    user = User(
        email="student@campusbite.local",
        full_name="Test Student",
        hashed_password=hash_password("test-password"),
        role=Role.STUDENT,
    )
    db.add(user)
    db.commit()

    login_response = client.post(
        "/api/v1/auth/login",
        json={"email": "STUDENT@CampusBite.local", "password": "test-password"},
    )
    assert login_response.status_code == 200
    token = login_response.json()["access_token"]

    me_response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_response.status_code == 200
    assert me_response.json()["email"] == "student@campusbite.local"
    assert me_response.json()["role"] == "STUDENT"
