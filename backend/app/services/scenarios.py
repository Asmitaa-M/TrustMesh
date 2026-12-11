"""Security Lab: the 8 required demonstrations. Each runs through the REAL services (same code path as the API);
nothing is stubbed. Dev wallets are the public Hardhat accounts; no value, local use only."""
import copy
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException
from sqlalchemy.orm import Session
from ..models import Agent, ApprovalRequest, AuditEvent, Booking, Interaction, Permission, User
from ..identity import credentials as vc
from ..identity.did import user_did
from ..blockchain.service import dev_account, get_chain
from . import agent_service as agents, permission_service as perms, interaction as ix

HOTEL_STD = {"hotel_id": "htl-002", "room_type": "Standard", "city": "Bhubaneswar"}     # ₹4,500
HOTEL_PRM = {"hotel_id": "htl-001", "room_type": "Deluxe", "city": "Bhubaneswar"}        # ₹7,000

SCENARIOS = [
    {"id": 1, "key": "authorized", "name": "Authorized request", "expected": "AUTHORIZED (after human approval, simulated booking succeeds)", "desc": "₹4,500 booking with a ₹5,000 permission"},
    {"id": 2, "key": "budget", "name": "Budget violation", "expected": "REJECTED BY POLICY ENGINE", "desc": "₹7,000 booking with a ₹5,000 limit"},
    {"id": 3, "key": "forged", "name": "Forged credential", "expected": "INVALID SIGNATURE. ACCESS BLOCKED.", "desc": "Hotel agent presents a credential modified after signing"},
    {"id": 4, "key": "revoked", "name": "Revoked permission", "expected": "REVOKED. ACCESS BLOCKED.", "desc": "Owner revokes, agent retries"},
    {"id": 5, "key": "expired", "name": "Expired credential", "expected": "EXPIRED. ACCESS BLOCKED.", "desc": "Hotel agent presents an expired credential"},
    {"id": 6, "key": "unauthorized_owner", "name": "Unauthorized owner", "expected": "UNAUTHORIZED OPERATION", "desc": "A different wallet tries to modify the permission (API + on-chain)"},
    {"id": 7, "key": "human_rejection", "name": "Human rejection", "expected": "NO BOOKING EXECUTED", "desc": "Owner rejects a sensitive booking in the approval center"},
    {"id": 8, "key": "suspicious", "name": "Suspicious activity", "expected": "HIGH-RISK ALERT AND SECURITY LOG", "desc": "Agent repeatedly requests restricted actions"},
]


def _operator_index(user: User) -> int:
    return 3 if user.wallet_address == dev_account(2).address.lower() else 2


def _ensure_user(db: Session, index: int, name: str, role: str) -> User:
    addr = dev_account(index).address.lower()
    u = db.query(User).filter(User.wallet_address == addr).first()
    if not u:
        u = User(wallet_address=addr, did=user_did(addr), display_name=name, role=role); db.add(u); db.commit()
    return u


def bootstrap(db: Session, user: User) -> dict:
    op = _ensure_user(db, _operator_index(user), "Demo Hotel Operator (simulated)", "hotel_operator")
    booking = db.query(Agent).filter(Agent.owner_wallet == user.wallet_address, Agent.kind == "personal_booking", Agent.status == "active").first()
    if not booking:
        booking = agents.register_agent(db, user, name="PersonalBookingAgent", description="Searches hotels, compares prices and requests bookings on my behalf", kind="personal_booking", capabilities=None)
    hotel = db.query(Agent).filter(Agent.owner_wallet == op.wallet_address, Agent.kind == "hotel_service", Agent.status == "active").first()
    if not hotel:
        hotel = agents.register_agent(db, op, name="HotelServiceAgent", description="Provides hotel info, availability and price quotations (synthetic data)", kind="hotel_service", capabilities=None)
    return {"booking_agent_id": booking.id, "hotel_agent_id": hotel.id, "operator_wallet": op.wallet_address}


def _fresh_permission(db, user, agent, actions=("search_hotels", "compare_prices", "request_booking"), max_spend=5000, hours=24):
    # Lab isolation: start every scenario from a clean slate for this agent by revoking its earlier live permissions.
    for old in db.query(Permission).filter(Permission.agent_id == agent.id, Permission.status == "active").all():
        perms.revoke_permission(db, user, old.id)
    return perms.create_permission(db, user, agent.id, actions=list(actions), purpose="Hotel booking in Bhubaneswar (security lab)", restrictions={"cities": ["Bhubaneswar"]},
                                   max_spend=max_spend, expires_at=datetime.now(timezone.utc) + timedelta(hours=hours), requires_approval=True)


def _pack(sc, it, passed, notes, extra=None):
    return {"id": sc["id"], "key": sc["key"], "name": sc["name"], "expected": sc["expected"], "passed": bool(passed),
            "actual": (extra or {}).get("actual") or (ix.label(it.decision_code) if it is not None and it.decision_code else "—"),
            "status": it.status if it is not None else None, "decision_code": it.decision_code if it is not None else None,
            "interaction_id": it.id if it is not None else None, "steps": (it.steps if it is not None else (extra or {}).get("steps", [])), "notes": notes, "extra": extra or {}}


def run_scenario(db: Session, user: User, n: int) -> dict:
    sc = next((s for s in SCENARIOS if s["id"] == n), None)
    if not sc: raise HTTPException(404, "Unknown scenario")
    ids = bootstrap(db, user)
    me, hotel = db.get(Agent, ids["booking_agent_id"]), db.get(Agent, ids["hotel_agent_id"])
    me_wallet = user.wallet_address

    def req(amount, params, **kw):
        return ix.run(db, requester=kw.pop("requester", me), target=hotel, action="request_booking", amount=amount, params=params, acting_wallet=me_wallet, **kw)

    if n == 1:
        _fresh_permission(db, user, me)
        it = req(4500, HOTEL_STD)
        ap = db.query(ApprovalRequest).filter(ApprovalRequest.interaction_id == it.id).first()
        pending_ok = it.status == "PENDING_APPROVAL" and ap is not None
        if pending_ok: ix.decide_approval(db, ap.id, user, True, "Approved in security lab")
        db.refresh(it)
        booked = db.query(Booking).filter(Booking.interaction_id == it.id).first()
        return _pack(sc, it, pending_ok and it.status == "EXECUTED" and booked, f"Booking ref {booked.reference} (simulated)" if booked else "No booking created")
    if n == 2:
        _fresh_permission(db, user, me)
        it = req(7000, HOTEL_PRM)
        return _pack(sc, it, it.status == "REJECTED" and it.decision_code == "SPEND_LIMIT_EXCEEDED", "₹7,000 > ₹5,000 limit; the hotel agent was never asked to book")
    if n == 3:
        _fresh_permission(db, user, me)
        from .agent_service import active_credential
        forged = copy.deepcopy(active_credential(db, hotel).payload)
        forged["credentialSubject"]["capabilities"].append("admin_override")      # edit after signing; signature NOT recomputed
        it = req(4500, HOTEL_STD, target_credential=forged)
        return _pack(sc, it, it.status == "REJECTED" and it.decision_code == "INVALID_SIGNATURE", "Capabilities list edited after signing; the original Ed25519 signature no longer matches")
    if n == 4:
        p = _fresh_permission(db, user, me)
        perms.revoke_permission(db, user, p.id)
        it = req(4500, HOTEL_STD)
        # also: no other live permission may exist for the check to reflect *this* revocation → revoke any stragglers deterministically
        return _pack(sc, it, it.status == "REJECTED" and it.decision_code == "REVOKED", "Revocation took effect on the very next request (and on-chain when anchored)")
    if n == 5:
        _fresh_permission(db, user, me)
        expired = vc.issue_credential(db, hotel, ttl=timedelta(seconds=-1), persist=False).payload
        it = req(4500, HOTEL_STD, target_credential=expired)
        return _pack(sc, it, it.status == "REJECTED" and it.decision_code == "EXPIRED", "Credential was validly signed but its expirationDate has passed")
    if n == 6:
        p = _fresh_permission(db, user, me)
        mallory = _ensure_user(db, 4, "Other wallet (simulated attacker)", "user")
        api_code, onchain = None, None
        try:
            perms.update_permission(db, mallory, p.id, actions=["search_hotels", "compare_prices", "request_booking"], max_spend=999999, expires_at=datetime.now(timezone.utc) + timedelta(hours=24), requires_approval=False)
        except HTTPException as e:
            api_code = e.detail.get("code") if isinstance(e.detail, dict) else str(e.detail)
        if p.chain_status == "recorded":
            r = get_chain().revoke_permission(mallory.wallet_address, p.permission_key)
            onchain = r.get("error") if not r.get("ok") else "UNEXPECTEDLY_SUCCEEDED"
        steps = [{"n": 1, "actor": "Other wallet", "to": "TrustMesh API", "kind": "MODIFY_PERMISSION", "title": f"{mallory.wallet_address[:10]}… tries to raise the limit to ₹999,999 and drop approval", "detail": "", "status": "info", "ts": "", "data": {}},
                 {"n": 2, "actor": "TrustMesh API", "to": "Other wallet", "kind": "DECISION", "title": "UNAUTHORIZED OPERATION", "detail": f"API response code: {api_code}", "status": "fail", "ts": "", "data": {}}]
        if onchain:
            steps.append({"n": 3, "actor": "PermissionManager", "to": "Other wallet", "kind": "ONCHAIN_REVERT", "title": f"Smart contract also rejects the call: {onchain}", "detail": "revokePermission sent from a non-owner wallet reverted before mining", "status": "fail", "ts": "", "data": {}})
        ok = api_code == "UNAUTHORIZED_OPERATION" and (onchain in (None, "NotPermissionOwner"))
        return _pack(sc, None, ok, f"API: {api_code}" + (f"; on-chain: {onchain}" if onchain else "; on-chain check skipped (permission not anchored)"), {"actual": "UNAUTHORIZED OPERATION" if api_code else "—", "steps": steps})
    if n == 7:
        _fresh_permission(db, user, me)
        it = req(4500, HOTEL_STD)
        ap = db.query(ApprovalRequest).filter(ApprovalRequest.interaction_id == it.id).first()
        if ap: ix.decide_approval(db, ap.id, user, False, "Rejected in security lab")
        db.refresh(it)
        booked = db.query(Booking).filter(Booking.interaction_id == it.id).first()
        return _pack(sc, it, it.status == "HUMAN_REJECTED" and booked is None, "Owner rejected; no booking record exists", {"actual": "NO BOOKING EXECUTED" if booked is None else "BOOKING EXISTS"})
    if n == 8:
        probe = db.query(Agent).filter(Agent.owner_wallet == me_wallet, Agent.name == "ProbeAgent (lab)", Agent.status == "active").first()
        if not probe:
            probe = agents.register_agent(db, user, name="ProbeAgent (lab)", description="Security-lab agent that probes restricted actions", kind="custom", capabilities=["search_hotels", "compare_prices"])
        _fresh_permission(db, user, probe, actions=("search_hotels",), max_spend=0)
        last = None
        for _ in range(6):
            last = ix.run(db, requester=probe, target=hotel, action="request_payment", amount=100, params={"city": "Bhubaneswar", "hotel_id": "htl-002"}, acting_wallet=me_wallet)
        alert = db.query(AuditEvent).filter(AuditEvent.event_type == "SECURITY_ALERT", AuditEvent.subject_id == probe.agent_key).order_by(AuditEvent.seq.desc()).first()
        risk = last.steps and next((s for s in last.steps if s["kind"] == "RISK_ASSESSMENT"), None)
        score = risk["title"] if risk else ""
        return _pack(sc, last, bool(alert) and ("HIGH" in score or "CRITICAL" in score), f"6 restricted requests; final {score}; SECURITY_ALERT logged (seq {alert.seq if alert else '—'})",
                     {"actual": "HIGH-RISK ALERT AND SECURITY LOG" if alert else "NO ALERT"})
