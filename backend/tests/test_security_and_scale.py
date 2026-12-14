import asyncio
import io
import sqlite3
import uuid
from fastapi import HTTPException, UploadFile

from app.config.database import AsyncSessionFactory
from app.core.security import create_password_reset_token
from app.services.ai.tools import tool_execute_readonly_sql
from app.services.storage_service import _resolve_safe_storage_path, save_uploaded_file
from scripts.db_backup import backup_sqlite, restore_sqlite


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


def test_prometheus_metrics_and_summary_endpoint(client, auth_headers):
    prom_res = client.get("/metrics")
    assert prom_res.status_code == 200
    assert "businessos_http_requests_total" in prom_res.text
    assert "businessos_database_up 1" in prom_res.text

    unauth_summary = client.get("/api/v1/metrics/summary")
    assert unauth_summary.status_code == 401

    auth_summary = client.get("/api/v1/metrics/summary", headers=auth_headers)
    assert auth_summary.status_code == 200
    data = auth_summary.json()["data"]
    assert data["requestsTotal"] >= 1
    assert data["database"] == "connected"


def test_sqlite_backup_and_restore_roundtrip(tmp_path):
    src_db = tmp_path / "source.db"
    conn = sqlite3.connect(str(src_db))
    conn.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, label TEXT)")
    conn.execute("INSERT INTO items (label) VALUES ('backup-ok')")
    conn.commit()
    conn.close()

    backup_dir = tmp_path / "backups"
    archive = backup_sqlite(src_db, backup_dir, keep=2)
    assert archive.exists()
    assert archive.name.endswith(".sqlite.gz")

    restored_db = tmp_path / "restored.db"
    restore_sqlite(archive, restored_db)
    verify_conn = sqlite3.connect(str(restored_db))
    row = verify_conn.execute("SELECT label FROM items WHERE id = 1").fetchone()
    verify_conn.close()
    assert row == ("backup-ok",)


def test_document_pdf_upload_preview_and_tenant_isolation(client, auth_headers):
    suffix = uuid.uuid4().hex[:8]
    pdf_bytes = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
    upload_res = client.post(
        "/api/v1/documents/upload",
        files={"file": (f"contract_{suffix}.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        headers=auth_headers,
    )
    assert upload_res.status_code == 201, upload_res.text
    doc_id = upload_res.json()["data"]["id"]

    try:
        # Unauthenticated inline file access must be blocked
        unauth_file = client.get(f"/api/v1/documents/{doc_id}/file")
        assert unauth_file.status_code == 401

        # Authenticated inline PDF preview returns 200 + inline PDF headers
        ok_file = client.get(f"/api/v1/documents/{doc_id}/file", headers=auth_headers)
        assert ok_file.status_code == 200
        assert ok_file.headers.get("content-type", "").startswith("application/pdf")
        assert "inline" in ok_file.headers.get("content-disposition", "").lower()
        assert ok_file.content.startswith(b"%PDF-1.4")

        # Isolated Tenant B must receive 404 on preview and download
        reg_res = client.post(
            "/api/v1/auth/register",
            json={
                "email": f"doc_iso_{suffix}@sec-test.io",
                "password": "StrongPassword123!",
                "first_name": "Doc",
                "last_name": "Iso",
                "organization_name": f"Doc Iso Corp {suffix}",
            },
        )
        assert reg_res.status_code == 201, reg_res.text
        other_headers = {"Authorization": f"Bearer {reg_res.json()['access_token']}"}
        assert client.get(f"/api/v1/documents/{doc_id}/file", headers=other_headers).status_code == 404
        assert client.get(f"/api/v1/documents/{doc_id}/download", headers=other_headers).status_code == 404
    finally:
        del_res = client.delete(f"/api/v1/documents/{doc_id}", headers=auth_headers)
        assert del_res.status_code == 200


def test_dashboard_department_scoping(client, auth_headers):
    org_res = client.get("/api/v1/organizations/current", headers=auth_headers)
    assert org_res.status_code == 200
    org_id = org_res.json()["data"]["id"]

    depts_res = client.get(f"/api/v1/departments/organization/{org_id}", headers=auth_headers)
    assert depts_res.status_code == 200
    depts = depts_res.json()["data"]
    assert len(depts) >= 2

    all_dash = client.get("/api/v1/dashboard", headers=auth_headers)
    assert all_dash.status_code == 200
    total_users = all_dash.json()["data"]["metrics"]["users"]["value"]

    dept_id = depts[0]["id"]
    scoped_dash = client.get(f"/api/v1/dashboard?department_id={dept_id}", headers=auth_headers)
    assert scoped_dash.status_code == 200
    scoped_users = scoped_dash.json()["data"]["metrics"]["users"]["value"]
    assert scoped_users <= total_users

    missing_dept = client.get(f"/api/v1/dashboard?department_id={uuid.uuid4()}", headers=auth_headers)
    assert missing_dept.status_code == 404
