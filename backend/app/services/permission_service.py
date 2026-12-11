from datetime import datetime, timedelta, timezone
from fastapi import HTTPException
from sqlalchemy.orm import Session
from ..models import Agent, Permission, User
from ..models.models import new_id
from ..security import crypto
from ..blockchain.service import get_chain
from ..permissions.engine import ALL_ACTIONS
from . import audit
from .agent_service import get_owned_agent


def _aware(dt):
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _validate(agent: Agent, actions: list[str], max_spend: int, expires_at: datetime):
    if not actions:
        raise HTTPException(422, "At least one action must be allowed")
    bad = [a for a in actions if a not in ALL_ACTIONS]
    if bad:
        raise HTTPException(422, f"Unknown actions: {bad}")
    outside = [a for a in actions if a not in agent.capabilities]
    if outside:
        raise HTTPException(422, f"Least privilege: agent '{agent.name}' did not declare these capabilities: {outside}")
    if any(a in ("request_booking", "request_payment") for a in actions) and max_spend <= 0:
        raise HTTPException(422, "Spending actions require max_spend > 0")
    if max_spend < 0 or max_spend > 10_000_000:
        raise HTTPException(422, "max_spend out of range")
    if _aware(expires_at) <= datetime.now(timezone.utc) + timedelta(seconds=30):
        raise HTTPException(422, "Expiry must be in the future")
    if _aware(expires_at) > datetime.now(timezone.utc) + timedelta(days=90):
        raise HTTPException(422, "Expiry may be at most 90 days ahead")


def create_permission(db: Session, user: User, agent_id: str, *, actions, purpose, restrictions, max_spend, expires_at, requires_approval) -> Permission:
    agent = get_owned_agent(db, user, agent_id)
    if agent.status != "active":
        raise HTTPException(409, "Cannot delegate to a deactivated agent")
    _validate(agent, actions, max_spend, expires_at)
    pid = new_id()
    p = Permission(id=pid, permission_key=crypto.keccak_bytes32(f"trustmesh:permission:{pid}"), agent_id=agent.id, owner_wallet=user.wallet_address,
                   allowed_actions=sorted(set(actions)), purpose=purpose, resource_restrictions=restrictions or {}, max_spend=max_spend,
                   requires_approval=requires_approval, expires_at=expires_at)
    db.add(p); db.commit()
    chain = get_chain()
    if chain.can_sign_for(user.wallet_address) and agent.chain_status == "recorded":
        r = chain.grant_permission(user.wallet_address, p.permission_key, agent.agent_key, p.allowed_actions, max_spend, int(_aware(expires_at).timestamp()),
                                   requires_approval, crypto.keccak_bytes32(purpose or "none"))
        if r.get("ok"):
            p.chain_tx_hash, p.chain_status = r["tx_hash"], "recorded"; audit.save_tx(db, "permission", r)
        else:
            p.chain_status = "failed"
    else:
        p.chain_status = "pending" if not chain.available() else "awaiting_owner_tx"
    db.commit()
    audit.record(db, "PERMISSION_GRANTED", subject_key=p.permission_key, actor=user.wallet_address,
                 payload={"agent": agent.name, "agent_key": agent.agent_key, "actions": p.allowed_actions, "max_spend": max_spend, "expires_at": _aware(expires_at).isoformat(),
                          "requires_approval": requires_approval, "chain_tx": p.chain_tx_hash})
    return p


def get_owned_permission(db: Session, user: User, permission_id: str) -> Permission:
    p = db.get(Permission, permission_id)
    if not p:
        raise HTTPException(404, "Permission not found")
    if p.owner_wallet != user.wallet_address:
        audit.record(db, "UNAUTHORIZED_OPERATION", severity="warning", subject_key=p.permission_key, actor=user.wallet_address,
                     payload={"operation": "permission_modify", "attempted_by": user.wallet_address, "owner": p.owner_wallet})
        raise HTTPException(403, {"code": "UNAUTHORIZED_OPERATION", "message": "Only the permission owner can modify or revoke it"})
    return p


def update_permission(db: Session, user: User, permission_id: str, *, actions, max_spend, expires_at, requires_approval) -> Permission:
    p = get_owned_permission(db, user, permission_id)
    if p.status != "active":
        raise HTTPException(409, "Revoked permissions cannot be modified — grant a new one")
    agent = db.get(Agent, p.agent_id)
    _validate(agent, actions, max_spend, expires_at)
    p.allowed_actions, p.max_spend, p.expires_at, p.requires_approval = sorted(set(actions)), max_spend, expires_at, requires_approval
    chain = get_chain()
    if p.chain_status == "recorded" and chain.can_sign_for(user.wallet_address):
        r = chain.update_permission(user.wallet_address, p.permission_key, p.allowed_actions, max_spend, int(_aware(expires_at).timestamp()), requires_approval)
        if r.get("ok"): p.chain_tx_hash = r["tx_hash"]; audit.save_tx(db, "permission", r)
    db.commit()
    audit.record(db, "PERMISSION_MODIFIED", subject_key=p.permission_key, actor=user.wallet_address,
                 payload={"actions": p.allowed_actions, "max_spend": max_spend, "expires_at": _aware(expires_at).isoformat(), "requires_approval": requires_approval})
    return p


def revoke_permission(db: Session, user: User, permission_id: str) -> Permission:
    p = get_owned_permission(db, user, permission_id)
    if p.status == "revoked":
        raise HTTPException(409, "Permission already revoked")
    p.status, p.revoked_at = "revoked", datetime.now(timezone.utc)
    chain = get_chain()
    tx = None
    if p.chain_status == "recorded" and chain.can_sign_for(user.wallet_address):
        r = chain.revoke_permission(user.wallet_address, p.permission_key)
        if r.get("ok"): tx = r["tx_hash"]; audit.save_tx(db, "permission", r)
    db.commit()
    audit.record(db, "PERMISSION_REVOKED", severity="warning", subject_key=p.permission_key, actor=user.wallet_address, payload={"chain_tx": tx, "agent_id": p.agent_id})
    return p
