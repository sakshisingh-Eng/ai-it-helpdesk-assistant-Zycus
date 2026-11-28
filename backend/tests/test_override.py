from conftest import chat

AGENT = {"X-Mock-Agent": "helpdesk.lead"}


def test_override_requires_reason_and_is_audited(client):
    cid = chat(client, "amit.s", "Teams is slow")["conversation_id"]
    url = f"/api/conversations/{cid}/override"

    r = client.post(url, json={"field": "priority", "value": "High", "reason": ""}, headers=AGENT)
    assert r.status_code == 422  # reason required

    r = client.post(url, json={"field": "priority", "value": "P0", "reason": "urgent demo"}, headers=AGENT)
    assert r.status_code == 400  # value must come from config

    r = client.post(url, json={"field": "priority", "value": "High", "reason": "CEO demo at 3pm"})
    assert r.status_code == 403  # not an agent

    r = client.post(url, json={"field": "priority", "value": "High",
                               "reason": "Blocks client call; password Summer@2026"}, headers=AGENT)
    assert r.status_code == 200 and r.json()["priority"] == "High"

    audit = client.get("/api/audit").json()
    entry = next(a for a in audit if a["action"] == "override")
    assert (entry["old_value"], entry["new_value"], entry["actor"]) == ("Medium", "High", "helpdesk.lead")
    assert "Summer@2026" not in entry["reason"]
    assert any(a["action"] == "decision" and a["conversation_id"] == cid for a in audit)
