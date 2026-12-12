import io


def test_audit_logs_and_creation(client, auth_headers):
    # 1. List audit logs (auto-seeds initial entries if empty)
    list_res = client.get("/api/v1/audit-logs", headers=auth_headers)
    assert list_res.status_code == 200, list_res.text
    data = list_res.json()["data"]
    assert isinstance(data["logs"], list)
    assert len(data["logs"]) >= 1
    first = data["logs"][0]
    assert "module" in first
    assert "severity" in first
    assert "status" in first

    # 2. Record a new persistent audit event
    create_res = client.post(
        "/api/v1/audit-logs",
        json={
            "action": "RBAC_MUTATION_DENIED",
            "title": "Blocked unauthorized policy write",
            "description": "Test compliance check blocked unprivileged request",
        },
        headers=auth_headers,
    )
    assert create_res.status_code == 201, create_res.text
    created = create_res.json()["data"]
    assert created["action"] == "RBAC_MUTATION_DENIED"
    assert created["module"] == "RBAC"
    assert created["severity"] == "WARNING"
    assert created["status"] == "BLOCKED"


def test_rag_documents_listing(client, auth_headers):
    res = client.get("/api/v1/rag/documents", headers=auth_headers)
    assert res.status_code == 200, res.text
    docs = res.json()["data"]["documents"]
    assert len(docs) >= 4
    assert any("ISO-27001" in d["title"] for d in docs)

    filtered = client.get("/api/v1/rag/documents?category=Finance", headers=auth_headers)
    assert filtered.status_code == 200
    f_docs = filtered.json()["data"]["documents"]
    assert len(f_docs) >= 1
    assert all(d["category"] == "Finance" for d in f_docs)


def test_dashboard_dynamic_employee_growth(client, auth_headers):
    res = client.get("/api/v1/dashboard", headers=auth_headers)
    assert res.status_code == 200, res.text
    data = res.json()["data"]
    growth = data["charts"]["employee_growth"]
    assert isinstance(growth, list) and len(growth) >= 1
    active_users = data["metrics"]["users"]["value"]
    assert growth[-1]["count"] == active_users


def test_document_version_history_persistence(client, auth_headers):
    # 1. Upload initial document v1.0
    v1_file = ("policy_v1.txt", io.BytesIO(b"Initial policy content v1"), "text/plain")
    up_res = client.post(
        "/api/v1/documents/upload",
        files={"file": v1_file},
        headers=auth_headers,
    )
    assert up_res.status_code == 201, up_res.text
    doc_id = up_res.json()["data"]["id"]

    # 2. Upload second version v2.0
    v2_file = ("policy_v2.txt", io.BytesIO(b"Updated policy content v2"), "text/plain")
    v2_res = client.post(
        f"/api/v1/documents/{doc_id}/versions",
        files={"file": v2_file},
        headers=auth_headers,
    )
    assert v2_res.status_code == 200, v2_res.text
    assert v2_res.json()["data"]["version"] == "2.0"

    # 3. Verify version history contains both v1.0 and v2.0
    vers_res = client.get(f"/api/v1/documents/{doc_id}/versions", headers=auth_headers)
    assert vers_res.status_code == 200, vers_res.text
    versions = vers_res.json()["data"]
    version_numbers = [v["version"] for v in versions]
    assert "1.0" in version_numbers
    assert "2.0" in version_numbers

    # 4. Clean up test document
    del_res = client.delete(f"/api/v1/documents/{doc_id}", headers=auth_headers)
    assert del_res.status_code == 200


def test_dashboard_ai_insights_and_analytics_export(client, auth_headers):
    insights_res = client.get("/api/v1/dashboard/ai-insights", headers=auth_headers)
    assert insights_res.status_code == 200, insights_res.text
    insights = insights_res.json()["data"]
    assert "summary" in insights
    assert isinstance(insights["trends"], list)
    assert isinstance(insights["recommendations"], list)

    analytics_res = client.get("/api/v1/analytics?period=all_time", headers=auth_headers)
    assert analytics_res.status_code == 200, analytics_res.text
    assert "charts_data" in analytics_res.json()["data"]

    export_res = client.get("/api/v1/analytics/export/csv?period=all_time", headers=auth_headers)
    assert export_res.status_code == 200
    assert "text/csv" in export_res.headers["content-type"]
    assert "Date,Daily Sales,Revenue" in export_res.text

    # Anchored default month window also returns populated telemetry
    month_res = client.get("/api/v1/analytics?period=month", headers=auth_headers)
    assert month_res.status_code == 200
    assert len(month_res.json()["data"]["charts_data"]) >= 1


def test_notification_preferences_persistence(client, auth_headers):
    get_res = client.get("/api/v1/notification-preferences", headers=auth_headers)
    assert get_res.status_code == 200, get_res.text
    orig = get_res.json()["data"]

    patch_res = client.patch(
        "/api/v1/notification-preferences",
        json={"sms_notifications": True, "digest_frequency": "Daily"},
        headers=auth_headers,
    )
    assert patch_res.status_code == 200, patch_res.text
    assert patch_res.json()["data"]["sms_notifications"] is True
    assert patch_res.json()["data"]["digest_frequency"] == "Daily"

    verify_res = client.get("/api/v1/notification-preferences", headers=auth_headers)
    assert verify_res.status_code == 200
    assert verify_res.json()["data"]["sms_notifications"] is True
    assert verify_res.json()["data"]["digest_frequency"] == "Daily"

    # Restore original
    client.patch(
        "/api/v1/notification-preferences",
        json={
            "sms_notifications": orig["sms_notifications"],
            "digest_frequency": orig["digest_frequency"],
        },
        headers=auth_headers,
    )
