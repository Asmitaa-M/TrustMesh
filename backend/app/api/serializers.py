from datetime import timezone
from sqlalchemy.orm import Session
from ..models import Agent, ApprovalRequest, AuditEvent, Credential, Interaction, Permission, RiskAssessment
from ..identity import credentials as vc
from ..services.agent_service import active_credential
from ..services.interaction import label


def iso(dt):
    if dt is None: return None
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat()


def agent_out(db: Session, a: Agent, me: str | None = None, detail: bool = False) -> dict:
    cred = active_credential(db, a)
    ver = vc.verify_credential(db, cred.payload) if cred else None
    d = {"id": a.id, "agent_key": a.agent_key, "name": a.name, "description": a.description, "kind": a.kind, "did": a.did, "owner_wallet": a.owner_wallet,
         "owner_did": a.owner_did, "capabilities": a.capabilities, "status": a.status, "identity_hash": a.identity_hash, "public_key": a.public_key,
         "chain_status": a.chain_status, "chain_tx_hash": a.chain_tx_hash, "reputation_score": a.reputation_score, "registered_at": iso(a.registered_at),
         "updated_at": iso(a.updated_at), "is_mine": bool(me and a.owner_wallet == me),
         "identity_status": ver["status"] if ver else "NO_CREDENTIAL",
         "credential": {"id": cred.id, "credential_id": cred.credential_id, "status": cred.status, "expires_at": iso(cred.expires_at)} if cred else None}
    if detail:
        d["permissions_count"] = db.query(Permission).filter(Permission.agent_id == a.id, Permission.status == "active").count()
        d["interactions_count"] = db.query(Interaction).filter(Interaction.requester_agent_id == a.id).count()
    return d


def cred_out(db: Session, c: Credential, full: bool = True) -> dict:
    exp = c.expires_at if c.expires_at.tzinfo else c.expires_at.replace(tzinfo=timezone.utc)
    from datetime import datetime
    live = "revoked" if c.status == "revoked" else "expired" if exp <= datetime.now(timezone.utc) else "active"
    d = {"id": c.id, "credential_id": c.credential_id, "agent_id": c.agent_id, "agent_name": c.agent.name if c.agent else None, "issuer_did": c.issuer_did,
         "subject_did": c.subject_did, "status": live, "issued_at": iso(c.issued_at), "expires_at": iso(c.expires_at), "revoked_at": iso(c.revoked_at), "revocation_reason": c.revocation_reason}
    if full:
        d["credential"] = c.payload
    return d


def perm_out(db: Session, p: Permission) -> dict:
    from datetime import datetime
    exp = p.expires_at if p.expires_at.tzinfo else p.expires_at.replace(tzinfo=timezone.utc)
    state = "revoked" if p.status == "revoked" else "expired" if exp <= datetime.now(timezone.utc) else "active"
    return {"id": p.id, "permission_key": p.permission_key, "agent_id": p.agent_id, "agent_name": p.agent.name if p.agent else None, "owner_wallet": p.owner_wallet,
            "allowed_actions": p.allowed_actions, "purpose": p.purpose, "resource_restrictions": p.resource_restrictions, "max_spend": p.max_spend, "spent_total": p.spent_total,
            "requires_approval": p.requires_approval, "state": state, "created_at": iso(p.created_at), "expires_at": iso(p.expires_at), "revoked_at": iso(p.revoked_at),
            "chain_status": p.chain_status, "chain_tx_hash": p.chain_tx_hash}


def interaction_out(db: Session, i: Interaction, full: bool = True) -> dict:
    rq, tg = db.get(Agent, i.requester_agent_id), db.get(Agent, i.target_agent_id)
    ra = db.query(RiskAssessment).filter(RiskAssessment.interaction_id == i.id).first()
    d = {"id": i.id, "requester": {"id": rq.id, "name": rq.name} if rq else None, "target": {"id": tg.id, "name": tg.name} if tg else None, "action": i.action, "amount": i.amount,
         "params": i.params, "status": i.status, "decision_code": i.decision_code, "decision_label": label(i.decision_code) if i.decision_code else i.status,
         "decision_reason": i.decision_reason, "created_at": iso(i.created_at), "risk": {"score": ra.score, "category": ra.category} if ra else None}
    if full:
        d.update({"steps": i.steps, "result": i.result, "risk_detail": risk_out(ra) if ra else None})
    return d


def risk_out(r: RiskAssessment) -> dict:
    return {"id": r.id, "interaction_id": r.interaction_id, "agent_id": r.agent_id, "score": r.score, "category": r.category, "anomalies": r.anomalies, "explanation": r.explanation,
            "explanation_source": r.explanation_source, "recommended_action": r.recommended_action, "created_at": iso(r.created_at)}


def approval_out(db: Session, a: ApprovalRequest) -> dict:
    ag = db.get(Agent, a.agent_id)
    return {"id": a.id, "interaction_id": a.interaction_id, "agent_id": a.agent_id, "agent_name": ag.name if ag else None, "operation": a.operation, "amount": a.amount,
            "spending_limit": a.spending_limit, "risk_score": a.risk_score, "summary": a.summary, "status": a.status, "created_at": iso(a.created_at), "expires_at": iso(a.expires_at),
            "decided_at": iso(a.decided_at), "decided_by": a.decided_by, "decision_note": a.decision_note}


def audit_out(e: AuditEvent) -> dict:
    return {"id": e.id, "seq": e.seq, "event_type": e.event_type, "severity": e.severity, "subject_id": e.subject_id, "actor": e.actor, "payload": e.payload, "prev_hash": e.prev_hash,
            "event_hash": e.event_hash, "created_at": iso(e.created_at), "chain_status": e.chain_status, "tx_hash": e.tx_hash, "block_number": e.block_number}
