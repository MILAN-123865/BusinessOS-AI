def test_list_workflows(client, auth_headers):
    response = client.get("/api/v1/workflows", headers=auth_headers)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["success"] is True
    assert isinstance(data["data"], list)
    assert len(data["data"]) >= 1


def test_create_workflow(client, auth_headers):
    payload = {
        "name": "Inventory Restock Automation",
        "description": "Trigger reorder PO when SKU units fall below 15.",
        "trigger": {
            "type": "ON_STOCK_THRESHOLD",
            "config": {"threshold": 15}
        },
        "actions": [
            {
                "id": "act-restock-1",
                "type": "CREATE_PO",
                "config": {"vendor": "Northwind Supplies"}
            }
        ]
    }
    response = client.post("/api/v1/workflows", json=payload, headers=auth_headers)
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["success"] is True
    wf_id = data["data"]["id"]
    assert data["data"]["name"] == payload["name"]

    # Verify fetching the created workflow
    get_res = client.get(f"/api/v1/workflows/{wf_id}", headers=auth_headers)
    assert get_res.status_code == 200
    assert get_res.json()["data"]["id"] == wf_id

    # Verify deleting the created workflow
    del_res = client.delete(f"/api/v1/workflows/{wf_id}", headers=auth_headers)
    assert del_res.status_code == 200
    assert del_res.json()["success"] is True

    missing_res = client.get(f"/api/v1/workflows/{wf_id}", headers=auth_headers)
    assert missing_res.status_code == 404


def test_workflow_lifecycle_and_execution(client, auth_headers):
    # 1. Update workflow status
    status_res = client.patch(
        "/api/v1/workflows/wf-1/status",
        json={"status": "PAUSED"},
        headers=auth_headers
    )
    assert status_res.status_code == 200
    assert status_res.json()["data"]["status"] == "PAUSED"

    # 2. Trigger workflow execution
    run_res = client.post("/api/v1/workflows/wf-1/run", headers=auth_headers)
    assert run_res.status_code == 200
    run_data = run_res.json()
    assert run_data["success"] is True
    assert run_data["data"]["status"] == "SUCCESS"
    assert len(run_data["data"]["logs"]) >= 1

    # 3. Retrieve execution logs
    execs_res = client.get("/api/v1/workflows/wf-1/executions", headers=auth_headers)
    assert execs_res.status_code == 200
    assert len(execs_res.json()["data"]) >= 1
