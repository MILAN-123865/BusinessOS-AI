import uuid


def test_unauthenticated_request_rejected(client):
    response = client.get("/api/v1/auth/me")
    assert response.status_code in [401, 403, 404]


def test_invalid_login_rejected(client):
    response = client.post(
        "/api/v1/auth/login",
        data={"username": "nonexistent@businessos.internal", "password": "WrongPassword123!"}
    )
    assert response.status_code in [400, 401, 404]


def test_malformed_login_rejected(client):
    response = client.post("/api/v1/auth/login", json={})
    assert response.status_code in [400, 422]


def test_registration_and_login_flow(client):
    unique_suffix = uuid.uuid4().hex[:8]
    test_email = f"lead_{unique_suffix}@enterprise-test.io"
    password = "StrongPassword123!"

    # 1. Register new organization & admin user
    reg_response = client.post(
        "/api/v1/auth/register",
        json={
            "email": test_email,
            "password": password,
            "first_name": "Elena",
            "last_name": "Rostova",
            "organization_name": f"Enterprise Dynamics {unique_suffix}"
        }
    )
    assert reg_response.status_code == 201, reg_response.text
    reg_data = reg_response.json()
    assert "access_token" in reg_data
    assert "refresh_token" in reg_data
    assert reg_data["user"]["email"] == test_email
    assert reg_data["user"]["is_superuser"] is True
    assert "Super Administrator" in reg_data["user"]["roles"]
    assert reg_data["user"]["organization_id"] is not None

    # 2. Test duplicate registration rejection
    dup_response = client.post(
        "/api/v1/auth/register",
        json={
            "email": test_email,
            "password": password,
            "first_name": "Duplicate",
            "last_name": "User",
            "organization_name": "Duplicate Corp"
        }
    )
    assert dup_response.status_code == 400

    # 3. Test login with newly registered credentials (including casing & whitespace)
    login_response = client.post(
        "/api/v1/auth/login",
        data={"username": f"  {test_email.upper()} ", "password": password}
    )
    assert login_response.status_code == 200, login_response.text
    login_data = login_response.json()
    assert "access_token" in login_data
    assert login_data["user"]["email"] == test_email
    assert login_data["user"]["organization_id"] is not None
    assert "Super Administrator" in login_data["user"]["roles"]

    # 4. Test refresh token lifecycle
    refresh_response = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": login_data["refresh_token"]}
    )
    assert refresh_response.status_code == 200, refresh_response.text
    assert "access_token" in refresh_response.json()


def test_forgot_and_reset_password_flow(client):
    unique_suffix = uuid.uuid4().hex[:8]
    test_email = f"reset_{unique_suffix}@enterprise-test.io"
    initial_password = "OldPassword123!"
    new_password = "NewPassword456!"

    # 1. Register user
    reg_res = client.post(
        "/api/v1/auth/register",
        json={
            "email": test_email,
            "password": initial_password,
            "first_name": "Reset",
            "last_name": "Tester",
            "organization_name": f"Reset Org {unique_suffix}"
        }
    )
    assert reg_res.status_code == 201, reg_res.text

    # 2. Request password reset (local env returns dev_reset_url containing ?token=...)
    forgot_res = client.post("/api/v1/auth/forgot-password", json={"email": test_email})
    assert forgot_res.status_code == 200, forgot_res.text
    dev_url = forgot_res.json().get("dev_reset_url")
    assert dev_url and "token=" in dev_url
    token = dev_url.split("token=")[-1]

    # 3. Unknown email still returns generic 200 without leaking existence
    unknown_res = client.post("/api/v1/auth/forgot-password", json={"email": "nobody@unknown.io"})
    assert unknown_res.status_code == 200
    assert unknown_res.json()["dev_reset_url"] is None

    # 4. Invalid reset token is rejected
    bad_reset = client.post(
        "/api/v1/auth/reset-password",
        json={"token": "invalid.jwt.token", "new_password": new_password}
    )
    assert bad_reset.status_code == 400

    # 5. Valid reset token updates password
    reset_res = client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": new_password}
    )
    assert reset_res.status_code == 200, reset_res.text

    # 6. Old password fails, new password succeeds
    old_login = client.post("/api/v1/auth/login", data={"username": test_email, "password": initial_password})
    assert old_login.status_code == 401

    new_login = client.post("/api/v1/auth/login", data={"username": test_email, "password": new_password})
    assert new_login.status_code == 200, new_login.text
