"""Interactions, tasks, approvals, risk, audit, blockchain, dashboard, system, API-key agent endpoint."""
import csv, io, json
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import func
from sqlalchemy.orm import Session
from ..core.config import get_settings
from ..core.database import get_db
from ..models import Agent, ApiKey, ApprovalRequest, AuditEvent, BlockchainTx, Booking, Interaction, Permission, RiskAssessment, User
from ..security import auth, crypto
from ..agents import personal_booking
from ..schemas.schemas import *
from ..services import audit, interaction as ix
from ..services.agent_service import get_owned_agent, active_credential
from ..blockchain.service import get_chain
from ..identity import credentials as vc
from . import serializers as ser

router = APIRouter()
UTC = timezone.utc


def _agent_or_404(db: Session, aid: str) -> Agent:
    a = db.get(Agent, aid)
    if not a: raise HTTPException(404, "Agent not found")
    return a


# ---------------- interactions ----------------
@router.post("/interactions", status_code=201, tags=["interactions"])
def create_interaction(body: InteractionIn, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    rq = get_owned_agent(db, user, body.requester_agent_id)
    tg = _agent_or_404(db, body.target_agent_id) if body.target_agent_id else None
    if (body.requester_credential or body.target_credential) and not get_settings().demo_mode:
        raise HTTPException(403, "Caller-supplied credentials are only accepted in demo mode (security lab)")
    it = ix.run(db, requester=rq, target=tg, action=body.action, amount=body.amount, params=body.params, acting_wallet=user.wallet_address,
                requester_credential=body.requester_credential, target_credential=body.target_credential)
    return ser.interaction_out(db, it)


@router.get("/interactions", tags=["interactions"])
def list_interactions(status: str | None = None, agent_id: str | None = None, limit: int = Query(50, le=200), user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    qs = db.query(Interaction).filter(Interaction.owner_wallet == user.wallet_address)
    if status: qs = qs.filter(Interaction.status == status)
    if agent_id: qs = qs.filter(Interaction.requester_agent_id == agent_id)
    return [ser.interaction_out(db, i, full=False) for i in qs.order_by(Interaction.created_at.desc()).limit(limit).all()]


@router.get("/interactions/{iid}", tags=["interactions"])
def get_interaction(iid: str, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    i = db.get(Interaction, iid)
    if not i or i.owner_wallet != user.wallet_address: raise HTTPException(404, "Interaction not found")
    return ser.interaction_out(db, i)


@router.post("/tasks/hotel-booking", tags=["interactions"])
def hotel_task(body: TaskIn, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    """The headline workflow: natural-language request → PersonalBookingAgent → HotelServiceAgent (search → compare → request booking)."""
    rq = get_owned_agent(db, user, body.agent_id)
    intent = personal_booking.parse_request(body.prompt)
    city, budget = intent["city"], intent["budget"]
    out = {"intent": intent, "interactions": []}
    s1 = ix.run(db, requester=rq, target=None, action="search_hotels", params={"city": city, "max_price": budget}, acting_wallet=user.wallet_address)
    out["interactions"].append(ser.interaction_out(db, s1))
    if s1.status != "EXECUTED":
        out["outcome"] = {"stage": "search", "status": s1.status, "label": ix.label(s1.decision_code)}; return out
    s2 = ix.run(db, requester=rq, target=db.get(Agent, s1.target_agent_id), action="compare_prices", params={"city": city, "max_price": budget}, acting_wallet=user.wallet_address)
    out["interactions"].append(ser.interaction_out(db, s2))
    quotes = (s2.result or {}).get("quotes", []) if s2.status == "EXECUTED" else []
    if not quotes:
        out["outcome"] = {"stage": "compare", "status": s2.status, "label": "No option within budget" if s2.status == "EXECUTED" else ix.label(s2.decision_code)}; return out
    best = quotes[0]
    out["selected"] = best
    if not body.auto_request_booking:
        out["outcome"] = {"stage": "compare", "status": "OK", "label": "Best option selected"}; return out
    s3 = ix.run(db, requester=rq, target=db.get(Agent, s1.target_agent_id), action="request_booking", amount=best["price"],
                params={"hotel_id": best["hotel_id"], "room_type": best["room_type"], "city": city}, acting_wallet=user.wallet_address)
    out["interactions"].append(ser.interaction_out(db, s3))
    out["outcome"] = {"stage": "booking", "status": s3.status, "label": ix.label(s3.decision_code), "interaction_id": s3.id}
    return out


@router.post("/agent-api/interactions", status_code=201, tags=["interactions"])
def agent_api_interaction(body: InteractionIn, x_api_key: str = Header(...), db: Session = Depends(get_db)):
    """Machine-to-machine entry point: an agent integration authenticates with an API key (bound to ONE agent). Same checks apply."""
    k = db.query(ApiKey).filter(ApiKey.key_hash == crypto.sha256_hex(x_api_key.encode())[2:], ApiKey.revoked == False).first()  # noqa: E712
    if not k: raise HTTPException(401, "Invalid or revoked API key")
    if body.requester_agent_id != k.agent_id: raise HTTPException(403, "API key is not bound to this agent")
    rq = db.get(Agent, k.agent_id)
    tg = _agent_or_404(db, body.target_agent_id) if body.target_agent_id else None
    it = ix.run(db, requester=rq, target=tg, action=body.action, amount=body.amount, params=body.params, acting_wallet=rq.owner_wallet)
    return ser.interaction_out(db, it)


# ---------------- approvals ----------------
@router.get("/approvals", tags=["approvals"])
def list_approvals(status: str | None = None, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    qs = db.query(ApprovalRequest).filter(ApprovalRequest.owner_wallet == user.wallet_address)
    now = datetime.now(UTC)
    for a in qs.filter(ApprovalRequest.status == "pending").all():     # lazily expire
        if (a.expires_at if a.expires_at.tzinfo else a.expires_at.replace(tzinfo=UTC)) <= now:
            a.status = "expired"
            it = db.get(Interaction, a.interaction_id)
            if it and it.status == "PENDING_APPROVAL": it.status, it.decision_code = "EXPIRED", "EXPIRED"
    db.commit()
    if status: qs = qs.filter(ApprovalRequest.status == status)
    return [ser.approval_out(db, a) for a in qs.order_by(ApprovalRequest.created_at.desc()).all()]


@router.get("/approvals/{aid}", tags=["approvals"])
def get_approval(aid: str, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    a = db.get(ApprovalRequest, aid)
    if not a or a.owner_wallet != user.wallet_address: raise HTTPException(404, "Approval not found")
    return {**ser.approval_out(db, a), "interaction": ser.interaction_out(db, db.get(Interaction, a.interaction_id))}


@router.post("/approvals/{aid}/decision", tags=["approvals"])
def decide(aid: str, body: DecisionIn, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    if not body.confirm: raise HTTPException(422, "Decision must be explicitly confirmed (confirm=true)")
    a = ix.decide_approval(db, aid, user, body.approve, body.note)
    return {**ser.approval_out(db, a), "interaction": ser.interaction_out(db, db.get(Interaction, a.interaction_id))}


@router.get("/bookings", tags=["approvals"])
def bookings(user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Booking).join(Agent, Agent.id == Booking.agent_id).filter(Agent.owner_wallet == user.wallet_address).order_by(Booking.created_at.desc()).all()
    return [{"id": b.id, "reference": b.reference, "hotel_name": b.hotel_name, "room_type": b.room_type, "amount": b.amount, "status": b.status, "simulated": True, "created_at": ser.iso(b.created_at), "interaction_id": b.interaction_id} for b in rows]


# ---------------- risk ----------------
@router.get("/risk/assessments", tags=["risk"])
def risk_list(limit: int = Query(50, le=200), category: str | None = None, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    ids = [a.id for a in db.query(Agent).filter(Agent.owner_wallet == user.wallet_address).all()]
    qs = db.query(RiskAssessment).filter(RiskAssessment.agent_id.in_(ids)) if ids else db.query(RiskAssessment).filter(False)
    if category: qs = qs.filter(RiskAssessment.category == category)
    out = []
    for r in qs.order_by(RiskAssessment.created_at.desc()).limit(limit).all():
        d = ser.risk_out(r); ag = db.get(Agent, r.agent_id); it = db.get(Interaction, r.interaction_id) if r.interaction_id else None
        d["agent_name"] = ag.name if ag else None; d["action"] = it.action if it else None; d["amount"] = it.amount if it else None; d["decision_label"] = ix.label(it.decision_code) if it and it.decision_code else None
        out.append(d)
    return out


@router.get("/risk/summary", tags=["risk"])
def risk_summary(user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    ids = [a.id for a in db.query(Agent).filter(Agent.owner_wallet == user.wallet_address).all()]
    rows = db.query(RiskAssessment).filter(RiskAssessment.agent_id.in_(ids)).all() if ids else []
    dist = {"LOW": 0, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 0}
    for r in rows: dist[r.category] += 1
    by_day: dict[str, list[int]] = {}
    for r in rows:
        d = (r.created_at if r.created_at.tzinfo else r.created_at.replace(tzinfo=UTC)).strftime("%Y-%m-%d %H:00")
        by_day.setdefault(d, []).append(r.score)
    trend = [{"bucket": k, "avg_score": round(sum(v) / len(v), 1), "count": len(v)} for k, v in sorted(by_day.items())][-24:]
    return {"distribution": dist, "trend": trend, "total": len(rows), "avg_score": round(sum(r.score for r in rows) / len(rows), 1) if rows else 0}


# ---------------- audit ----------------
@router.get("/audit/events", tags=["audit"])
def audit_events(event_type: str | None = None, severity: str | None = None, chain_status: str | None = None, q: str | None = None, limit: int = Query(100, le=500),
                 offset: int = 0, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    qs = db.query(AuditEvent)
    if event_type: qs = qs.filter(AuditEvent.event_type == event_type)
    if severity: qs = qs.filter(AuditEvent.severity == severity)
    if chain_status: qs = qs.filter(AuditEvent.chain_status == chain_status)
    if q: qs = qs.filter((AuditEvent.event_hash.contains(q)) | (AuditEvent.tx_hash.contains(q)) | (AuditEvent.actor.contains(q)))
    total = qs.count()
    return {"total": total, "events": [ser.audit_out(e) for e in qs.order_by(AuditEvent.seq.desc()).offset(offset).limit(limit).all()]}


@router.get("/audit/types", tags=["audit"])
def audit_types(user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    return sorted(r[0] for r in db.query(AuditEvent.event_type).distinct().all())


@router.get("/audit/verify-chain", tags=["audit"])
def verify_chain(user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    return audit.verify_chain(db)


@router.get("/audit/events/{eid}/verify", tags=["audit"])
def verify_event(eid: str, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    r = audit.verify_event_on_chain(db, eid)
    if not r["found"]: raise HTTPException(404, "Event not found")
    return r


@router.post("/audit/sync", tags=["audit"])
def sync(user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    return audit.sync_pending(db)


@router.get("/audit/export", tags=["audit"])
def export(format: str = Query("json", pattern="^(json|csv)$"), user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    rows = [ser.audit_out(e) for e in db.query(AuditEvent).order_by(AuditEvent.seq).all()]
    chain = audit.verify_chain(db)
    if format == "csv":
        buf = io.StringIO(); w = csv.writer(buf)
        w.writerow(["seq", "time", "type", "severity", "actor", "event_hash", "chain_status", "tx_hash", "block"])
        for r in rows: w.writerow([r["seq"], r["created_at"], r["event_type"], r["severity"], r["actor"], r["event_hash"], r["chain_status"], r["tx_hash"] or "", r["block_number"] or ""])
        return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="trustmesh-audit.csv"'})
    body = json.dumps({"generated_at": datetime.now(UTC).isoformat(), "network": get_chain().info(), "chain_integrity": chain, "events": rows}, indent=2)
    return Response(body, media_type="application/json", headers={"Content-Disposition": 'attachment; filename="trustmesh-audit.json"'})


# ---------------- blockchain ----------------
@router.get("/chain/info", tags=["blockchain"])
def chain_info(user: User = Depends(auth.get_current_user)):
    return get_chain().info()


@router.get("/chain/txs", tags=["blockchain"])
def chain_txs(limit: int = Query(50, le=200), user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    return [{"tx_hash": t.tx_hash, "kind": t.kind, "contract_name": t.contract_name, "contract": t.contract, "method": t.method, "from": t.from_address, "block_number": t.block_number,
             "gas_used": t.gas_used, "status": t.status, "network": t.network, "chain_id": t.chain_id, "created_at": ser.iso(t.created_at)}
            for t in db.query(BlockchainTx).order_by(BlockchainTx.created_at.desc()).limit(limit).all()]


@router.get("/chain/tx/{tx_hash}", tags=["blockchain"])
def chain_tx(tx_hash: str, user: User = Depends(auth.get_current_user)):
    t = get_chain().get_tx(tx_hash)
    if not t: raise HTTPException(404, "Transaction not found on the connected chain (or chain unavailable)")
    return t


# ---------------- dashboard / system ----------------
@router.get("/dashboard/stats", tags=["dashboard"])
def stats(user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    me_ = user.wallet_address
    mine = db.query(Agent).filter(Agent.owner_wallet == me_).all()
    now = datetime.now(UTC)
    verified = sum(1 for a in mine if a.status == "active" and (lambda c: c and vc.verify_credential(db, c.payload)["valid"])(active_credential(db, a)))
    perms = db.query(Permission).filter(Permission.owner_wallet == me_).all()
    active_perms = [p for p in perms if p.status == "active" and (p.expires_at if p.expires_at.tzinfo else p.expires_at.replace(tzinfo=UTC)) > now]
    ids = [a.id for a in mine]
    risks = db.query(RiskAssessment).filter(RiskAssessment.agent_id.in_(ids)).all() if ids else []
    dist = {"LOW": 0, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 0}
    for r in risks: dist[r.category] += 1
    alerts = db.query(AuditEvent).filter(AuditEvent.severity.in_(["warning", "critical"])).order_by(AuditEvent.seq.desc()).limit(6).all()
    latest = db.query(Interaction).filter(Interaction.owner_wallet == me_).order_by(Interaction.created_at.desc()).limit(6).all()
    expiring = [{"permission_id": p.id, "agent": p.agent.name, "expires_at": ser.iso(p.expires_at), "seconds_left": int(((p.expires_at if p.expires_at.tzinfo else p.expires_at.replace(tzinfo=UTC)) - now).total_seconds())} for p in active_perms]
    return {"agents_total": len(mine), "agents_verified": verified, "agents_revoked": sum(1 for a in mine if a.status == "inactive"),
            "permissions_active": len(active_perms), "permissions_revoked": sum(1 for p in perms if p.status == "revoked"),
            "approvals_pending": db.query(ApprovalRequest).filter(ApprovalRequest.owner_wallet == me_, ApprovalRequest.status == "pending").count(),
            "risk_distribution": dist, "alerts": [ser.audit_out(e) for e in alerts], "latest_interactions": [ser.interaction_out(db, i, full=False) for i in latest],
            "chain": {"anchored_events": db.query(AuditEvent).filter(AuditEvent.chain_status == "recorded").count(), "pending_events": db.query(AuditEvent).filter(AuditEvent.chain_status.in_(["pending", "failed"])).count(),
                      "transactions": db.query(BlockchainTx).count(), "total_events": db.query(AuditEvent).count()},
            "expiring_permissions": sorted(expiring, key=lambda x: x["seconds_left"])[:5], "bookings": db.query(Booking).join(Agent, Agent.id == Booking.agent_id).filter(Agent.owner_wallet == me_).count()}


@router.get("/health", tags=["system"])
def health():
    return {"status": "ok", "time": datetime.now(UTC).isoformat()}


@router.get("/system/status", tags=["system"])
def system_status(user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    from ..services import llm
    s = get_settings()
    return {"api": "ok", "database": {"url": s.database_url.split("///")[0] + "///…", "agents": db.query(Agent).count(), "events": db.query(AuditEvent).count()},
            "blockchain": get_chain().info(), "llm": {"provider": s.llm_provider, "enabled": llm.enabled(), "note": "LLM is used for wording only; authorization is always rule-based"},
            "demo_mode": s.demo_mode, "audit_chain": audit.verify_chain(db),
            "compliance_note": "DID/VC concepts are implemented in a simplified form and are NOT fully W3C-compliant."}
