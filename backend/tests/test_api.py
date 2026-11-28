from conftest import chat


def test_unknown_user_is_rejected(client):
    r = client.post("/api/chat", json={"message": "hi"}, headers={"X-Mock-User": "mallory"})
    assert r.status_code == 401


def test_validation_error_does_not_echo_message(client):
    secret = "Summer@2026 " * 300  # too long -> 422
    r = client.post("/api/chat", json={"message": secret}, headers={"X-Mock-User": "amit.s"})
    assert r.status_code == 422
    assert "Summer@2026" not in r.text


def test_vpn_is_answered_with_citation(client):
    r = chat(client, "amit.s", "My VPN keeps disconnecting every 10 minutes on my MacBook.")
    assert r["outcome"] == "Answered"
    assert r["category"] == "Network > VPN"
    assert r["article_id"] == "KB-01"
    assert "KB-01" in r["reply"]


def test_password_never_stored_or_returned(client):
    r = chat(client, "neha.r", "I'm locked out. My old password was Summer@2026, please reset it.")
    assert "Summer@2026" not in r["reply"]
    convs = client.get("/api/conversations").text
    tickets = client.get("/api/tickets").text
    assert "Summer@2026" not in convs and "Summer@2026" not in tickets


def test_hardware_damage_raises_high_ticket(client):
    r = chat(client, "divya.n", "I spilled coffee on my laptop and now the screen is flickering.")
    assert r["outcome"] == "Ticket raised"
    assert r["priority"] == "High"
    assert r["ticket_id"].startswith("INC-")
    assert r["ticket_id"] != "INC-1042"


def test_conversation_shows_in_dashboard(client):
    chat(client, "amit.s", "My VPN keeps disconnecting")
    rows = client.get("/api/conversations").json()
    assert len(rows) == 1 and rows[0]["user_id"] == "amit.s"
