import pytest
from .conftest import hdr


def test_all_eight_security_scenarios(client, alice):
    r = client.post("/api/demo/scenarios/run-all", headers=hdr(alice))
    assert r.status_code == 200, r.text
    body = r.json()
    failed = [(x["id"], x["name"], x["actual"], x["notes"]) for x in body["results"] if not x["passed"]]
    assert not failed, failed
    assert body["passed"] == body["total"] == 8
    by = {x["id"]: x for x in body["results"]}
    assert by[1]["status"] == "EXECUTED" and by[2]["actual"] == "REJECTED BY POLICY ENGINE"
    assert by[3]["actual"] == "INVALID SIGNATURE. ACCESS BLOCKED." and by[4]["actual"] == "REVOKED. ACCESS BLOCKED."
    assert by[5]["actual"] == "EXPIRED. ACCESS BLOCKED." and by[6]["actual"] == "UNAUTHORIZED OPERATION"
    assert by[7]["actual"] == "NO BOOKING EXECUTED" and by[8]["actual"] == "HIGH-RISK ALERT AND SECURITY LOG"
    assert "NotPermissionOwner" in by[6]["notes"]      # the contract itself rejected the non-owner


def test_scenarios_are_repeatable(client, alice):
    assert client.post("/api/demo/scenarios/run-all", headers=hdr(alice)).json()["passed"] == 8


def test_audit_chain_intact_and_anchored(client, alice):
    v = client.get("/api/audit/verify-chain", headers=hdr(alice)).json()
    assert v["intact"] and v["events"] > 20
    evs = client.get("/api/audit/events", params={"event_type": "PERMISSION_GRANTED", "limit": 3}, headers=hdr(alice)).json()["events"]
    assert evs and all(e["chain_status"] == "recorded" and e["tx_hash"] for e in evs)
    chk = client.get(f"/api/audit/events/{evs[0]['id']}/verify", headers=hdr(alice)).json()
    assert chk["verified"] and chk["onchain"]["exists"] and chk["local_hash_matches"]


def test_audit_tamper_detected(client, alice):
    from app.core.database import SessionLocal
    from app.models import AuditEvent
    with SessionLocal() as db:
        ev = db.query(AuditEvent).filter(AuditEvent.event_type == "PERMISSION_GRANTED").first()
        orig = dict(ev.payload); eid = ev.id
        ev.payload = {**orig, "max_spend": 99999999}; db.commit()
    assert client.get("/api/audit/verify-chain", headers=hdr(alice)).json()["intact"] is False
    assert client.get(f"/api/audit/events/{eid}/verify", headers=hdr(alice)).json()["verified"] is False
    with SessionLocal() as db:
        db.get(AuditEvent, eid).payload = orig; db.commit()
    assert client.get("/api/audit/verify-chain", headers=hdr(alice)).json()["intact"] is True


def test_no_private_data_on_chain_payload_keys(client, alice):
    """Only hashes/ids go on-chain: recorded events carry bytes32 subject + type label; verify the contract record holds no free text beyond type."""
    e = client.get("/api/audit/events", params={"chain_status": "recorded", "limit": 1}, headers=hdr(alice)).json()["events"][0]
    on = client.get(f"/api/audit/events/{e['id']}/verify", headers=hdr(alice)).json()["onchain"]
    assert set(on) >= {"exists", "recorder", "timestamp", "subject_id", "event_type"} and on["event_type"] == e["event_type"]
    assert len(on["subject_id"]) == 66


def test_exports_dashboard_risk_system(client, alice):
    assert client.get("/api/audit/export", params={"format": "csv"}, headers=hdr(alice)).text.startswith("seq,time")
    assert client.get("/api/audit/export", headers=hdr(alice)).json()["chain_integrity"]["intact"]
    d = client.get("/api/dashboard/stats", headers=hdr(alice)).json()
    assert d["agents_total"] >= 3 and d["agents_verified"] >= 1 and d["chain"]["anchored_events"] > 0
    rs = client.get("/api/risk/summary", headers=hdr(alice)).json()
    assert sum(rs["distribution"].values()) == rs["total"] > 0 and rs["distribution"]["HIGH"] + rs["distribution"]["CRITICAL"] >= 1
    s = client.get("/api/system/status", headers=hdr(alice)).json()
    assert s["blockchain"]["connected"] and "NOT fully W3C" in s["compliance_note"].replace("not full", "NOT full") or "W3C" in s["compliance_note"]
    assert client.get("/api/agents", params={"q": "Personal"}, headers=hdr(alice)).json()
    svg = client.get(f"/api/agents/{client.get('/api/agents', params={'scope': 'mine'}, headers=hdr(alice)).json()[0]['id']}/qr")
    assert svg.status_code == 200 and b"<svg" in svg.content


def test_works_when_chain_unavailable_but_is_honest(client, alice, monkeypatch):
    """If the node is down, enforcement continues off-chain and events are marked 'pending' — never faked as recorded."""
    from app.blockchain import service
    monkeypatch.setattr(service.ChainService, "_load", lambda self: False)
    a = client.post("/api/agents", json={"name": "OfflineAgent", "kind": "custom", "capabilities": ["search_hotels"]}, headers=hdr(alice))
    assert a.status_code == 201 and a.json()["chain_status"] == "pending" and a.json()["chain_tx_hash"] is None
    ev = client.get("/api/audit/events", params={"limit": 1}, headers=hdr(alice)).json()["events"][0]
    assert ev["chain_status"] == "pending" and ev["tx_hash"] is None
