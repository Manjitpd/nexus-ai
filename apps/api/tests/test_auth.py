import uuid

import pytest

from app.core.accounts import SEED_PASSWORD
from app.core.config import get_settings
from app.core.security import create_access_token
from app.db.seed import ensure_seed_passwords
from app.db.session import SessionLocal


def _login(client, email: str, password: str = SEED_PASSWORD):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="module", autouse=True)
def seed_passwords():
    with SessionLocal() as session:
        ensure_seed_passwords(session)
        session.commit()


def test_successful_login(client):
    response = _login(client, "ananya.sen@example.com")

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["expires_in"] > 0
    assert body["employee"]["email"] == "ananya.sen@example.com"
    assert body["employee"]["role"] == "admin"
    assert body["employee"]["designation"] == "HR Admin"
    assert "password" not in body["employee"]


def test_invalid_email(client):
    response = _login(client, "nobody@example.com")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_credentials"


def test_incorrect_password(client):
    response = _login(client, "ananya.sen@example.com", "wrong-password")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_credentials"


def test_invalid_login_body_does_not_echo_the_password(client):
    response = client.post(
        "/api/auth/login",
        json={"email": "ananya.sen@example.com", "password": 12345},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert "12345" not in response.text


def test_valid_token_returns_current_employee(client):
    token = _login(client, "rohan.mehta@example.com").json()["access_token"]

    response = client.get("/api/auth/me", headers=_auth(token))

    assert response.status_code == 200
    body = response.json()
    assert body["email"] == "rohan.mehta@example.com"
    assert body["department"] == "IT"
    assert body["designation"] == "Support Engineer"


def test_expired_token_is_rejected(client):
    employee_id = uuid.UUID(_login(client, "rohan.mehta@example.com").json()["employee"]["id"])
    token, _expires_in = create_access_token(employee_id, expires_minutes=-1)

    response = client.get("/api/employees/me", headers=_auth(token))

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "token_expired"


def test_invalid_token_is_rejected(client):
    response = client.get("/api/auth/me", headers=_auth("not-a-token"))

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "token_invalid"


def test_missing_token_is_unauthorized(client):
    response = client.get("/api/employees")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


def test_admin_can_list_employees_and_view_another_profile(client):
    admin_token = _login(client, "ananya.sen@example.com").json()["access_token"]
    employee_token = _login(client, "priya.nair@example.com").json()["access_token"]
    priya = client.get("/api/auth/me", headers=_auth(employee_token)).json()

    directory = client.get("/api/employees", headers=_auth(admin_token))
    profile = client.get(f"/api/employees/{priya['id']}", headers=_auth(admin_token))

    assert directory.status_code == 200
    assert len(directory.json()) >= 5
    assert profile.status_code == 200
    assert profile.json()["email"] == "priya.nair@example.com"


def test_employee_cannot_list_or_open_another_profile(client):
    rohan_token = _login(client, "rohan.mehta@example.com").json()["access_token"]
    priya = _login(client, "priya.nair@example.com").json()["employee"]

    directory = client.get("/api/employees", headers=_auth(rohan_token))
    other = client.get(f"/api/employees/{priya['id']}", headers=_auth(rohan_token))
    own = client.get("/api/employees/me", headers=_auth(rohan_token))

    assert directory.status_code == 403
    assert other.status_code == 403
    assert own.status_code == 200
    assert own.json()["email"] == "rohan.mehta@example.com"


def test_personal_records_follow_the_token_not_a_requested_employee(client):
    rohan = _login(client, "rohan.mehta@example.com").json()
    priya = _login(client, "priya.nair@example.com").json()

    rohan_balances = client.get(
        f"/api/me/leave-balances?employee_id={priya['employee']['id']}",
        headers=_auth(rohan["access_token"]),
    )
    priya_balances = client.get("/api/me/leave-balances", headers=_auth(priya["access_token"]))

    assert rohan_balances.status_code == 200
    assert priya_balances.status_code == 200
    assert {row["employee_id"] for row in rohan_balances.json()} == {rohan["employee"]["id"]}
    assert {row["employee_id"] for row in priya_balances.json()} == {priya["employee"]["id"]}
    rohan_casual = next(row for row in rohan_balances.json() if row["leave_type"] == "casual")
    priya_casual = next(row for row in priya_balances.json() if row["leave_type"] == "casual")
    assert rohan_casual["remaining_days"] != priya_casual["remaining_days"]

    for path in ("/api/me/leave-requests", "/api/me/tickets", "/api/me/conversations"):
        response = client.get(path, headers=_auth(rohan["access_token"]))
        assert response.status_code == 200
        assert all(row["employee_id"] == rohan["employee"]["id"] for row in response.json())


def test_demo_login_switches_only_predefined_employees(client):
    options = client.get("/api/auth/demo-employees")
    assert options.status_code == 200
    codes = {item["employee_code"] for item in options.json()}
    assert {"EMP001", "EMP004", "EMP005"} <= codes

    switched = client.post("/api/auth/demo-login", json={"employee_code": "EMP004"})
    assert switched.status_code == 200
    token = switched.json()["access_token"]
    me = client.get("/api/auth/me", headers=_auth(token))
    assert me.json()["employee_code"] == "EMP004"
    assert me.json()["email"] == "rohan.mehta@example.com"

    unknown = client.post("/api/auth/demo-login", json={"employee_code": "EMP999"})
    assert unknown.status_code == 404

    arbitrary = client.post(
        "/api/auth/demo-login",
        json={"employee_code": "EMP004", "employee_id": str(uuid.uuid4())},
    )
    assert arbitrary.status_code == 200
    assert arbitrary.json()["employee"]["employee_code"] == "EMP004"


def test_demo_login_is_disabled_in_production(client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(
        "app.services.auth.get_settings",
        lambda: settings.model_copy(update={"app_env": "production"}),
    )

    login = client.post("/api/auth/demo-login", json={"employee_code": "EMP001"})
    listing = client.get("/api/auth/demo-employees")

    assert login.status_code == 404
    assert login.json()["error"]["code"] == "demo_disabled"
    assert listing.status_code == 404


def test_demo_login_can_be_disabled_with_configuration(client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(
        "app.services.auth.get_settings",
        lambda: settings.model_copy(update={"demo_login_enabled": False}),
    )

    response = client.post("/api/auth/demo-login", json={"employee_code": "EMP001"})

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "demo_disabled"
