def test_openapi_schema_generated(client):
    response = client.get("/api/v1/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert "openapi" in schema
    assert "paths" in schema
    assert "/health" in schema["paths"] or "/api/v1/dashboard/metrics" in schema["paths"]


def test_public_docs_accessible(client):
    response = client.get("/docs")
    assert response.status_code == 200


def test_global_search_scoped_and_documents(client, auth_headers):
    # Ensure starter knowledge base docs are seeded first
    client.get("/api/v1/rag/documents", headers=auth_headers)

    # Search for a policy title
    kb_res = client.get("/api/v1/search", params={"q": "ISO-27001"}, headers=auth_headers)
    assert kb_res.status_code == 200, kb_res.text
    kb_payload = kb_res.json()["data"]
    assert kb_payload["total"] >= 1
    assert any(r["url"] == "/knowledge-base" for r in kb_payload["results"])

    # Search for a seeded client and ensure URL points to valid /clients route
    client_res = client.get("/api/v1/search", params={"q": "Alfreds"}, headers=auth_headers)
    assert client_res.status_code == 200, client_res.text
    client_results = client_res.json()["data"]["results"]
    assert all(r["url"] == "/clients" for r in client_results if r["type"] == "client")


def test_commerce_multi_tenant_isolation(client, auth_headers):
    import uuid

    suffix = uuid.uuid4().hex[:6]

    # Tenant A creates Product, Inventory, and Order (even if mismatched organization_id passed, backend forces Tenant A)
    prod_res = client.post(
        "/api/v1/products",
        json={
            "name": f"Scoped Widget {suffix}",
            "sku": f"SKU-ISO-{suffix}",
            "price": 49.5,
            "category": "Hardware",
            "organization_id": str(uuid.uuid4()),
        },
        headers=auth_headers,
    )
    assert prod_res.status_code == 201, prod_res.text
    product_id = prod_res.json()["data"]["id"]

    inv_res = client.post(
        "/api/v1/inventory",
        json={"product_id": product_id, "quantity": 12, "location": "Vault A"},
        headers=auth_headers,
    )
    assert inv_res.status_code == 201, inv_res.text
    inventory_id = inv_res.json()["data"]["id"]

    ord_res = client.post(
        "/api/v1/orders",
        json={"order_number": f"ORD-ISO-{suffix}", "total_amount": 198.0, "status": "Pending"},
        headers=auth_headers,
    )
    assert ord_res.status_code == 201, ord_res.text
    order_id = ord_res.json()["data"]["id"]

    # Register an isolated Tenant B workspace
    reg_res = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"tenantb_{suffix}@iso-test.io",
            "password": "StrongPassword123!",
            "first_name": "Tenant",
            "last_name": "Two",
            "organization_name": f"Tenant Two Corp {suffix}",
        },
    )
    assert reg_res.status_code == 201, reg_res.text
    tenant_b_headers = {"Authorization": f"Bearer {reg_res.json()['access_token']}"}

    # Tenant B must receive 404 for Tenant A's Product, Inventory, and Order reads & mutations
    for method, url, body in [
        ("GET", f"/api/v1/products/{product_id}", None),
        ("PATCH", f"/api/v1/products/{product_id}", {"price": 1.0}),
        ("DELETE", f"/api/v1/products/{product_id}", None),
        ("GET", f"/api/v1/inventory/{inventory_id}", None),
        ("PATCH", f"/api/v1/inventory/{inventory_id}", {"quantity": 999}),
        ("DELETE", f"/api/v1/inventory/{inventory_id}", None),
        ("GET", f"/api/v1/orders/{order_id}", None),
        ("PATCH", f"/api/v1/orders/{order_id}", {"status": "Cancelled"}),
        ("DELETE", f"/api/v1/orders/{order_id}", None),
    ]:
        res = client.request(method, url, json=body, headers=tenant_b_headers)
        assert res.status_code == 404, f"{method} {url} leaked cross-tenant access: {res.status_code}"

    # Tenant A cleans up its own test records
    assert client.delete(f"/api/v1/orders/{order_id}", headers=auth_headers).status_code == 200
    assert client.delete(f"/api/v1/inventory/{inventory_id}", headers=auth_headers).status_code == 200
    assert client.delete(f"/api/v1/products/{product_id}", headers=auth_headers).status_code == 200
