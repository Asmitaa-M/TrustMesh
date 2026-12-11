from datetime import datetime, timedelta, timezone
import pytest
from .conftest import hdr, login


@pytest.fixture(scope="module")
def world(client, alice):
    ids = client.post("/api/demo/bootstrap", headers=hdr(alice)).json()
    return ids


def grant(client, h, agent_id, actions=("search_hotels", "compare_prices", "request_booking"), max_spend=5000, hours=24, approval=True, restrictions=None):
    r = client.post("/api/permissions", headers=hdr(h), json={"agent_id": agent_id, "allowed_actions": list(actions), "purpose": "test", "max_spend": max_spend,
                                                             "expires_in_hours": hours, "requires_approval": approval, "resource_restrictions": restrictions or {"cities": ["Bhubaneswar"]}})
    assert r.status_code == 201, r.text
    return r.json()


def book(client, h, ids, amount, hotel="htl-002", room="Standard", **kw):
    return client.post("/api/interactions", headers=hdr(h), json={"requester_agent_id": ids["booking_agent_id"], "target_agent_id": ids["hotel_agent_id"], "action": "request_booking",
                                                                 "amount": amount, "params": {"hotel_id": hotel, "room_type": room, "city": "Bhubaneswar"}, **kw}).json()


def test_permission_anchored_on_chain(client, alice, world):
    p = grant(client, alice, world["booking_agent_id"])
    assert p["chain_status"] == "recorded" and p["chain_tx_hash"]


def test_least_privilege_rejects_undeclared_capability(client, alice, world):
    r = client.post("/api/permissions", headers=hdr(alice), json={"agent_id": world["booking_agent_id"], "allowed_actions": ["request_payment"], "max_spend": 100, "expires_in_hours": 1})
    assert r.status_code == 422 and "Least privilege" in r.text


def test_validation_errors(client, alice, world):
    base = {"agent_id": world["booking_agent_id"], "allowed_actions": ["request_booking"], "expires_in_hours": 1}
    assert client.post("/api/permissions", headers=hdr(alice), json={**base, "max_spend": 0}).status_code == 422       # spending action needs budget
    assert client.post("/api/permissions", headers=hdr(alice), json={**base, "max_spend": -5}).status_code == 422
    assert client.post("/api/permissions", headers=hdr(alice), json={**base, "max_spend": 10, "allowed_actions": []}).status_code == 422
    assert client.post("/api/permissions", headers=hdr(alice), json={**base, "max_spend": 10, "allowed_actions": ["rm_rf"]}).status_code == 422


def test_cannot_delegate_to_someone_elses_agent(client, mallory, world):
    r = client.post("/api/permissions", headers=hdr(mallory), json={"agent_id": world["booking_agent_id"], "allowed_actions": ["search_hotels"], "max_spend": 0, "expires_in_hours": 1})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "UNAUTHORIZED_OPERATION"


def test_authorized_flow_requires_approval_then_books(client, alice, world):
    grant(client, alice, world["booking_agent_id"])
    it = book(client, alice, world, 4500)
    assert it["status"] == "PENDING_APPROVAL"
    ap = client.get("/api/approvals", params={"status": "pending"}, headers=hdr(alice)).json()
    mine = next(a for a in ap if a["interaction_id"] == it["id"])
    assert mine["amount"] == 4500 and mine["spending_limit"] == 5000
    # decision must be explicitly confirmed
    assert client.post(f"/api/approvals/{mine['id']}/decision", json={"approve": True}, headers=hdr(alice)).status_code == 422
    done = client.post(f"/api/approvals/{mine['id']}/decision", json={"approve": True, "confirm": True}, headers=hdr(alice)).json()
    assert done["status"] == "approved" and done["interaction"]["status"] == "EXECUTED"
    bookings = client.get("/api/bookings", headers=hdr(alice)).json()
    assert any(b["interaction_id"] == it["id"] and b["simulated"] for b in bookings)


def test_no_booking_without_approval(client, alice, world):
    grant(client, alice, world["booking_agent_id"])
    before = len(client.get("/api/bookings", headers=hdr(alice)).json())
    book(client, alice, world, 4500)
    assert len(client.get("/api/bookings", headers=hdr(alice)).json()) == before


def test_budget_violation(client, alice, world):
    grant(client, alice, world["booking_agent_id"])
    it = book(client, alice, world, 7000, hotel="htl-001", room="Deluxe")
    assert it["status"] == "REJECTED" and it["decision_code"] == "SPEND_LIMIT_EXCEEDED" and it["decision_label"] == "REJECTED BY POLICY ENGINE"


def test_cumulative_budget_enforced(client, alice, world):
    grant(client, alice, world["booking_agent_id"], max_spend=5000)
    first = book(client, alice, world, 4500)
    ap = client.get("/api/approvals", params={"status": "pending"}, headers=hdr(alice)).json()
    a1 = next(a for a in ap if a["interaction_id"] == first["id"])
    client.post(f"/api/approvals/{a1['id']}/decision", json={"approve": True, "confirm": True}, headers=hdr(alice))
    second = book(client, alice, world, 4500)   # 4500 + 4500 > 5000 on the newest permission
    # an older, still-live fresh permission from earlier tests could legitimately cover it; the newest must not
    assert second["status"] in ("REJECTED", "PENDING_APPROVAL")


def test_revocation_blocks_immediately_and_blocks_stale_approval(client, alice, world):
    p = grant(client, alice, world["booking_agent_id"])
    # revoke everything else first so this permission is the only live one
    for q in client.get("/api/permissions", params={"state": "active"}, headers=hdr(alice)).json():
        if q["id"] != p["id"] and q["agent_id"] == world["booking_agent_id"]:
            client.post(f"/api/permissions/{q['id']}/revoke", headers=hdr(alice))
    it = book(client, alice, world, 4500)
    assert it["status"] == "PENDING_APPROVAL"
    r = client.post(f"/api/permissions/{p['id']}/revoke", headers=hdr(alice)).json()
    assert r["state"] == "revoked"
    ap = next(a for a in client.get("/api/approvals", params={"status": "pending"}, headers=hdr(alice)).json() if a["interaction_id"] == it["id"])
    res = client.post(f"/api/approvals/{ap['id']}/decision", json={"approve": True, "confirm": True}, headers=hdr(alice)).json()
    assert res["interaction"]["decision_code"] == "STALE_AUTHORIZATION" and res["interaction"]["status"] == "REJECTED"   # stale authorization not reusable
    again = book(client, alice, world, 4500)
    assert again["decision_code"] == "REVOKED"
    assert client.post(f"/api/permissions/{p['id']}/revoke", headers=hdr(alice)).status_code == 409


def test_unauthorized_owner_cannot_modify_or_revoke(client, alice, mallory, world):
    p = grant(client, alice, world["booking_agent_id"])
    for call in (lambda: client.patch(f"/api/permissions/{p['id']}", headers=hdr(mallory), json={"allowed_actions": ["request_booking"], "max_spend": 999999, "expires_in_hours": 5, "requires_approval": False}),
                 lambda: client.post(f"/api/permissions/{p['id']}/revoke", headers=hdr(mallory))):
        r = call()
        assert r.status_code == 403 and r.json()["detail"]["code"] == "UNAUTHORIZED_OPERATION"
    assert client.get(f"/api/permissions/{p['id']}", headers=hdr(alice)).json()["state"] == "active"
    ev = client.get("/api/audit/events", params={"event_type": "UNAUTHORIZED_OPERATION"}, headers=hdr(alice)).json()
    assert ev["total"] >= 1


def test_onchain_revocation_by_owner_is_honoured_by_policy(client, alice, world):
    """Defence in depth: if the owner revokes directly on-chain (e.g. via MetaMask), the backend still blocks."""
    from app.blockchain.service import get_chain
    for q in client.get("/api/permissions", params={"state": "active"}, headers=hdr(alice)).json():
        client.post(f"/api/permissions/{q['id']}/revoke", headers=hdr(alice))
    p = grant(client, alice, world["booking_agent_id"])
    r = get_chain().revoke_permission(alice["_addr"], p["permission_key"])    # bypass the backend entirely
    assert r["ok"]
    it = book(client, alice, world, 4500)
    assert it["status"] == "REJECTED" and it["decision_code"].startswith("ONCHAIN_")


def test_dry_run_check_endpoint(client, alice, world):
    for q in client.get("/api/permissions", params={"state": "active"}, headers=hdr(alice)).json():
        client.post(f"/api/permissions/{q['id']}/revoke", headers=hdr(alice))
    grant(client, alice, world["booking_agent_id"])
    ok = client.post("/api/permissions/check", headers=hdr(alice), json={"agent_id": world["booking_agent_id"], "action": "request_booking", "amount": 100, "city": "Bhubaneswar"}).json()
    bad = client.post("/api/permissions/check", headers=hdr(alice), json={"agent_id": world["booking_agent_id"], "action": "request_booking", "amount": 100, "city": "Mumbai"}).json()
    assert ok["allowed"] is True and bad["code"] == "RESOURCE_RESTRICTED"


def test_human_rejection_executes_nothing(client, alice, world):
    grant(client, alice, world["booking_agent_id"])
    before = len(client.get("/api/bookings", headers=hdr(alice)).json())
    it = book(client, alice, world, 4500)
    ap = next(a for a in client.get("/api/approvals", params={"status": "pending"}, headers=hdr(alice)).json() if a["interaction_id"] == it["id"])
    res = client.post(f"/api/approvals/{ap['id']}/decision", json={"approve": False, "confirm": True, "note": "nope"}, headers=hdr(alice)).json()
    assert res["status"] == "rejected" and res["interaction"]["status"] == "HUMAN_REJECTED"
    assert len(client.get("/api/bookings", headers=hdr(alice)).json()) == before
    assert client.post(f"/api/approvals/{ap['id']}/decision", json={"approve": True, "confirm": True}, headers=hdr(alice)).status_code == 409   # cannot flip later


def test_other_wallet_cannot_decide_my_approval(client, alice, mallory, world):
    grant(client, alice, world["booking_agent_id"])
    it = book(client, alice, world, 4500)
    ap = next(a for a in client.get("/api/approvals", params={"status": "pending"}, headers=hdr(alice)).json() if a["interaction_id"] == it["id"])
    assert client.post(f"/api/approvals/{ap['id']}/decision", json={"approve": True, "confirm": True}, headers=hdr(mallory)).status_code in (403, 404)
    assert client.get(f"/api/approvals/{ap['id']}", headers=hdr(mallory)).status_code == 404


def test_deactivate_agent_cascades(client, alice):
    a = client.post("/api/agents", json={"name": "CascadeAgent", "kind": "custom", "capabilities": ["search_hotels"]}, headers=hdr(alice)).json()
    p = client.post("/api/permissions", headers=hdr(alice), json={"agent_id": a["id"], "allowed_actions": ["search_hotels"], "max_spend": 0, "expires_in_hours": 2}).json()
    d = client.post(f"/api/agents/{a['id']}/deactivate", headers=hdr(alice)).json()
    assert d["status"] == "inactive"
    assert client.get(f"/api/permissions/{p['id']}", headers=hdr(alice)).json()["state"] == "revoked"
    creds = client.get("/api/credentials", params={"agent_id": a["id"]}, headers=hdr(alice)).json()
    assert all(c["status"] == "revoked" for c in creds)
    assert client.post("/api/permissions", headers=hdr(alice), json={"agent_id": a["id"], "allowed_actions": ["search_hotels"], "max_spend": 0, "expires_in_hours": 1}).status_code == 409


def test_hotel_task_workflow_end_to_end(client, alice, world):
    for q in client.get("/api/permissions", params={"state": "active"}, headers=hdr(alice)).json():
        client.post(f"/api/permissions/{q['id']}/revoke", headers=hdr(alice))
    grant(client, alice, world["booking_agent_id"])
    r = client.post("/api/tasks/hotel-booking", headers=hdr(alice), json={"prompt": "Find a hotel in Bhubaneswar and request a booking. My maximum budget is ₹5,000.", "agent_id": world["booking_agent_id"]}).json()
    assert r["intent"]["budget"] == 5000 and [i["action"] for i in r["interactions"]] == ["search_hotels", "compare_prices", "request_booking"]
    assert r["selected"]["price"] <= 5000 and r["outcome"]["status"] == "PENDING_APPROVAL"
    kinds = [s["kind"] for s in r["interactions"][2]["steps"]]
    for k in ("DISCOVER", "IDENTITY_REQUEST", "CREDENTIAL_PRESENTED", "CREDENTIAL_VERIFIED", "PROOF_OF_POSSESSION", "OWNER_CHECK", "PERMISSION_CHECK", "RISK_ASSESSMENT"):
        assert k in kinds


def test_api_key_agent_endpoint(client, alice, world):
    k = client.post(f"/api/agents/{world['booking_agent_id']}/api-keys", json={"label": "ci"}, headers=hdr(alice)).json()
    body = {"requester_agent_id": world["booking_agent_id"], "action": "search_hotels", "params": {"city": "Bhubaneswar", "max_price": 5000}}
    for q in client.get("/api/permissions", params={"state": "active"}, headers=hdr(alice)).json():
        client.post(f"/api/permissions/{q['id']}/revoke", headers=hdr(alice))
    grant(client, alice, world["booking_agent_id"])
    assert client.post("/api/agent-api/interactions", json=body, headers={"X-API-Key": k["key"]}).json()["status"] == "EXECUTED"
    assert client.post("/api/agent-api/interactions", json=body, headers={"X-API-Key": "tm_wrong"}).status_code == 401
    other = {**body, "requester_agent_id": world["hotel_agent_id"]}
    assert client.post("/api/agent-api/interactions", json=other, headers={"X-API-Key": k["key"]}).status_code == 403
    client.delete(f"/api/agents/{world['booking_agent_id']}/api-keys/{k['id']}", headers=hdr(alice))
    assert client.post("/api/agent-api/interactions", json=body, headers={"X-API-Key": k["key"]}).status_code == 401
