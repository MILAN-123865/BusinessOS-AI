import asyncio
import io
import uuid
from fastapi import HTTPException, UploadFile

from app.config.database import AsyncSessionFactory
from app.core.security import create_password_reset_token
from app.services.ai.tools import tool_execute_readonly_sql
from app.services.storage_service import _resolve_safe_storage_path, save_uploaded_file


def test_health_check_and_security_headers(client):
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["status"] == "HEALTHY"
    assert data["database"] == "connected"
    assert data["cache"] in ("redis", "memory-fallback")

    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "DENY"
    assert res.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
    assert "camera=()" in res.headers.get("Permissions-Policy", "")


def test_register_duplicate_org_name_rejected(client):
    suffix = uuid.uuid4().hex[:8]
    org_name = f"Security Corp {suffix}"
    first = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"founder_{suffix}@sec-test.io",
            "password": "StrongPassword123!",
            "first_name": "Founder",
            "last_name": "One",
            "organization_name": org_name,
        },
    )
    assert first.status_code == 201, first.text

    hijack_attempt = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"attacker_{suffix}@sec-test.io",
            "password": "StrongPassword123!",
            "first_name": "Attacker",
            "last_name": "Two",
            "organization_name": org_name,
        },
    )
    assert hijack_attempt.status_code == 409, hijack_attempt.text


def test_login_rate_limiting_and_logout_revocation(client):
    suffix = uuid.uuid4().hex[:8]
    email = f"ratelimit_{suffix}@sec-test.io"
    password = "StrongPassword123!"

    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "first_name": "Rate",
            "last_name": "Tester",
            "organization_name": f"RateOrg {suffix}",
        },
    )
    assert reg.status_code == 201, reg.text
    tokens = reg.json()

    # 1. Verify logout revokes both access and refresh tokens
    logout_res = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": tokens["refresh_token"]},
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert logout_res.status_code == 200

    reused_access = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert reused_access.status_code == 401

    reused_refresh = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert reused_refresh.status_code == 401

    # 2. Verify brute-force wrong password rate limiting triggers HTTP 429
    for _ in range(5):
        bad = client.post(
            "/api/v1/auth/login",
            data={"username": email, "password": "WrongPassword!"},
        )
        assert bad.status_code == 401

    locked = client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": "WrongPassword!"},
    )
    assert locked.status_code == 429
    assert "Retry-After" in locked.headers


def test_password_reset_token_rejected_as_api_bearer(client):
    reset_jwt = create_password_reset_token(subject="admin@example.com")
    res = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {reset_jwt}"},
    )
    assert res.status_code == 401


def test_settings_patch_validates_schema(client, auth_headers):
    invalid_timeout = client.patch(
        "/api/v1/settings",
        json={"security": {"sessionTimeoutMinutes": 0}},
        headers=auth_headers,
    )
    assert invalid_timeout.status_code == 422

    invalid_cidr = client.patch(
        "/api/v1/settings",
        json={"security": {"allowedIpRanges": ["not-an-ip"]}},
        headers=auth_headers,
    )
    assert invalid_cidr.status_code == 422

    invalid_extra = client.patch(
        "/api/v1/settings",
        json={"security": {"unknownArbitraryKey": True}},
        headers=auth_headers,
    )
    assert invalid_extra.status_code == 422


def test_ai_sql_blocks_sensitive_tables_and_comments():
    async def _run():
        async with AsyncSessionFactory() as session:
            blocked_users = await tool_execute_readonly_sql(session, "SELECT email, hashed_password FROM users")
            assert blocked_users["success"] is False
            assert "Security violation" in blocked_users["error"]

            blocked_pragma = await tool_execute_readonly_sql(session, "PRAGMA table_info(users)")
            assert blocked_pragma["success"] is False

            blocked_stacked = await tool_execute_readonly_sql(session, "SELECT 1; DROP TABLE clients")
            assert blocked_stacked["success"] is False

            safe_select = await tool_execute_readonly_sql(session, "SELECT COUNT(*) AS total FROM clients")
            assert safe_select["success"] is True
            assert safe_select["row_count"] == 1

    asyncio.run(_run())


def test_storage_traversal_and_blocked_extension_rejected():
    try:
        _resolve_safe_storage_path("../../.env")
        assert False, "Path traversal outside STORAGE_ROOT must raise HTTPException"
    except HTTPException as exc:
        assert exc.status_code == 403

    async def _upload_blocked():
        upload = UploadFile(filename="payload.exe", file=io.BytesIO(b"MZ_test"))
        try:
            await save_uploaded_file(upload, f"sec_{uuid.uuid4().hex[:6]}")
            assert False, "Executable upload must be rejected"
        except HTTPException as exc:
            assert exc.status_code == 400

    asyncio.run(_upload_blocked())
