import pytest


def test_ai_chat_and_session_lifecycle(client, auth_headers):
    # 1. Send prompt to autonomous copilot
    payload = {
        "message": "Provide an executive briefing with revenue and active tasks."
    }
    chat_res = client.post("/api/v1/ai/chat", json=payload, headers=auth_headers)
    assert chat_res.status_code == 200, chat_res.text
    chat_data = chat_res.json()
    assert chat_data["success"] is True
    session_id = chat_data["data"]["sessionId"]
    reply_msg = chat_data["data"]["message"]
    assert reply_msg["role"] == "assistant"
    assert len(reply_msg["content"]) > 10

    # 2. List sessions and check our new session is included
    sessions_res = client.get("/api/v1/ai/sessions", headers=auth_headers)
    assert sessions_res.status_code == 200
    sessions_data = sessions_res.json()
    assert sessions_data["success"] is True
    session_ids = [s["id"] for s in sessions_data["data"]]
    assert session_id in session_ids

    # 3. Retrieve session message history
    history_res = client.get(f"/api/v1/ai/chat/{session_id}", headers=auth_headers)
    assert history_res.status_code == 200
    history_data = history_res.json()
    assert history_data["success"] is True
    messages = history_data["data"]
    # Should have at least user message and assistant message
    assert len(messages) >= 2
    assert messages[0]["role"] == "user"
    assert messages[1]["role"] == "assistant"

    # 4. Delete the session
    del_res = client.delete(f"/api/v1/ai/sessions/{session_id}", headers=auth_headers)
    assert del_res.status_code == 200
    assert del_res.json()["success"] is True


def test_ai_text_to_sql_execution(client, auth_headers):
    payload = {
        "message": "SQL: SELECT company_name, city, country FROM clients LIMIT 3"
    }
    chat_res = client.post("/api/v1/ai/chat", json=payload, headers=auth_headers)
    assert chat_res.status_code == 200, chat_res.text
    chat_data = chat_res.json()
    assert chat_data["success"] is True
    content = chat_data["data"]["message"]["content"]
    assert "Query Executed" in content or "Rows" in content or "clients" in content.lower() or "company" in content.lower()


def test_ai_chat_sse_streaming(client, auth_headers):
    res = client.post(
        "/api/v1/ai/chat/stream",
        json={"message": "SQL: SELECT COUNT(*) AS total_clients FROM clients"},
        headers=auth_headers,
    )
    assert res.status_code == 200, res.text
    assert "text/event-stream" in res.headers["content-type"]
    body = res.text
    assert '"type": "session"' in body
    assert '"type": "delta"' in body
    assert '"type": "done"' in body


def test_rag_persistent_index_and_search(client, auth_headers):
    import uuid
    token = uuid.uuid4().hex[:6]
    doc_id = f"kb_test_{token}"
    idx_res = client.post(
        "/api/v1/rag/index",
        json={
            "id": doc_id,
            "title": f"Disaster Recovery {token} SLA",
            "category": "Operations",
            "content": f"Primary database failover ({token}) completes within 15 seconds across availability zones.",
            "tags": ["failover", "sla", token],
        },
        headers=auth_headers,
    )
    assert idx_res.status_code == 200, idx_res.text
    assert idx_res.json()["data"]["id"] == doc_id

    list_res = client.get("/api/v1/rag/documents", headers=auth_headers)
    assert list_res.status_code == 200
    ids = [d["id"] for d in list_res.json()["data"]["documents"]]
    assert doc_id in ids

    search_res = client.post(
        "/api/v1/rag/search",
        json={"query": f"failover {token} availability zones", "top_k": 3},
        headers=auth_headers,
    )
    assert search_res.status_code == 200
    assert any(r["id"] == doc_id for r in search_res.json()["data"]["results"])
