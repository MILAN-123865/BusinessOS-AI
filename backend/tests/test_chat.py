import uuid


def test_chat_channels_and_message_lifecycle(client, auth_headers):
    # 1. List channels (auto-bootstraps starter channels if empty)
    list_res = client.get("/api/v1/chats", headers=auth_headers)
    assert list_res.status_code == 200, list_res.text
    channels = list_res.json()["data"]["channels"]
    assert isinstance(channels, list)
    assert len(channels) >= 1

    # 2. Create a new project channel
    ch_name = f"Project Alpha {uuid.uuid4().hex[:6]}"
    create_res = client.post(
        "/api/v1/chats",
        json={"name": ch_name, "type": "project"},
        headers=auth_headers,
    )
    assert create_res.status_code == 201, create_res.text
    channel_id = create_res.json()["data"]["id"]
    assert create_res.json()["data"]["name"] == ch_name

    # 3. Send a message
    msg_res = client.post(
        f"/api/v1/chats/{channel_id}/messages",
        json={"content": "Initial project kickoff sync", "type": "text"},
        headers=auth_headers,
    )
    assert msg_res.status_code == 201, msg_res.text
    msg_data = msg_res.json()["data"]
    msg_id = msg_data["id"]
    assert msg_data["content"] == "Initial project kickoff sync"
    assert msg_data["is_edited"] is False

    # 4. List messages in channel
    history_res = client.get(f"/api/v1/chats/{channel_id}/messages", headers=auth_headers)
    assert history_res.status_code == 200, history_res.text
    messages = history_res.json()["data"]["messages"]
    assert any(m["id"] == msg_id for m in messages)

    # 5. Edit message
    edit_res = client.patch(
        f"/api/v1/messages/{msg_id}",
        json={"content": "Updated kickoff sync agenda"},
        headers=auth_headers,
    )
    assert edit_res.status_code == 200, edit_res.text
    assert edit_res.json()["data"]["content"] == "Updated kickoff sync agenda"
    assert edit_res.json()["data"]["is_edited"] is True

    # 6. Toggle reaction on and off
    react_on = client.post(
        f"/api/v1/messages/{msg_id}/reactions",
        json={"emoji": "👍"},
        headers=auth_headers,
    )
    assert react_on.status_code == 200, react_on.text
    reactions = react_on.json()["data"]["reactions"]
    assert len(reactions) == 1
    assert reactions[0]["emoji"] == "👍"
    assert reactions[0]["count"] == 1

    react_off = client.post(
        f"/api/v1/messages/{msg_id}/reactions",
        json={"emoji": "👍"},
        headers=auth_headers,
    )
    assert react_off.status_code == 200, react_off.text
    assert react_off.json()["data"]["reactions"] == []

    # 7. Delete message
    del_res = client.delete(f"/api/v1/messages/{msg_id}", headers=auth_headers)
    assert del_res.status_code == 200, del_res.text
    assert del_res.json()["success"] is True


def test_chat_websocket_realtime_broadcast(client, auth_headers):
    list_res = client.get("/api/v1/chats", headers=auth_headers)
    assert list_res.status_code == 200
    channel_id = list_res.json()["data"]["channels"][0]["id"]
    token = auth_headers["Authorization"].split(" ", 1)[1]

    with client.websocket_connect(f"/api/v1/chats/{channel_id}/ws?token={token}") as ws:
        hello = ws.receive_json()
        assert hello["event"] == "connected"
        assert hello["channel_id"] == channel_id

        ws.send_json({"event": "ping"})
        pong = ws.receive_json()
        assert pong["event"] == "pong"

        post_res = client.post(
            f"/api/v1/chats/{channel_id}/messages",
            json={"content": "Live WebSocket broadcast check", "type": "text"},
            headers=auth_headers,
        )
        assert post_res.status_code == 201
        pushed = ws.receive_json()
        assert pushed["event"] == "message.created"
        assert pushed["message"]["content"] == "Live WebSocket broadcast check"
