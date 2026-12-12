from app.core.security import create_access_token


def test_settings_persistence_and_rbac(client, auth_headers):
    # 1. Admin retrieves persisted organization settings
    get_res = client.get("/api/v1/settings", headers=auth_headers)
    assert get_res.status_code == 200, get_res.text
    initial_data = get_res.json()["data"]
    assert "general" in initial_data
    assert "security" in initial_data
    assert "notifications" in initial_data
    assert "features" in initial_data

    original_currency = initial_data["general"].get("currency", "USD")

    # 2. Admin updates settings
    patch_res = client.patch(
        "/api/v1/settings",
        json={
            "general": {"currency": "INR"},
            "security": {"mfaRequired": True},
        },
        headers=auth_headers,
    )
    assert patch_res.status_code == 200, patch_res.text
    updated = patch_res.json()["data"]
    assert updated["general"]["currency"] == "INR"
    assert updated["security"]["mfaRequired"] is True

    # 3. Verify changes persisted in subsequent GET
    verify_res = client.get("/api/v1/settings", headers=auth_headers)
    assert verify_res.status_code == 200
    assert verify_res.json()["data"]["general"]["currency"] == "INR"
    assert verify_res.json()["data"]["security"]["mfaRequired"] is True

    # 4. Non-admin user without organization.manage cannot update settings (403 Forbidden)
    employee_token = create_access_token(subject="nancy.davolio@northwind.com")
    employee_headers = {"Authorization": f"Bearer {employee_token}"}
    forbidden_res = client.patch(
        "/api/v1/settings",
        json={"general": {"currency": "EUR"}},
        headers=employee_headers,
    )
    assert forbidden_res.status_code == 403, forbidden_res.text

    # 5. Restore original setting values
    restore_res = client.patch(
        "/api/v1/settings",
        json={
            "general": {"currency": original_currency},
            "security": {"mfaRequired": initial_data["security"].get("mfaRequired", False)},
        },
        headers=auth_headers,
    )
    assert restore_res.status_code == 200


def test_role_and_permission_mutations_require_rbac(client):
    employee_token = create_access_token(subject="nancy.davolio@northwind.com")
    employee_headers = {"Authorization": f"Bearer {employee_token}"}

    role_res = client.post(
        "/api/v1/roles",
        json={"name": "Unauthorized Role", "description": "Should be denied"},
        headers=employee_headers,
    )
    assert role_res.status_code == 403, role_res.text

    perm_res = client.post(
        "/api/v1/permissions",
        json={"name": "hack.manage", "description": "Should be denied"},
        headers=employee_headers,
    )
    assert perm_res.status_code == 403, perm_res.text
