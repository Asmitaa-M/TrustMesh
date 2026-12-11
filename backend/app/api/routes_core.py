"""Auth, profile, agents, credentials, permissions."""
import io
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session
from ..core.database import get_db
from ..core.config import get_settings
from ..models import Agent, ApiKey, Credential, Permission, User
from ..security import auth, crypto
from ..identity import credentials as vc
from ..identity.did import user_did
from ..permissions import engine as policy
from ..schemas.schemas import *
from ..services import agent_service as agents, audit, permission_service as perms
from . import serializers as ser

router = APIRouter()


# ---------------- auth ----------------
@router.post("/auth/nonce", tags=["auth"])
def nonce(body: NonceIn, db: Session = Depends(get_db)):
    addr = auth.normalize_address(body.address)
    row = auth.create_challenge(db, addr)
    return {"address": addr, "nonce": row.nonce, "message": row.message, "expires_at": ser.iso(row.expires_at)}


@router.post("/auth/verify", tags=["auth"])
def verify(body: VerifyIn, db: Session = Depends(get_db)):
    addr = auth.normalize_address(body.address)
    if not auth.verify_challenge(db, addr, body.signature):
        audit.record(db, "AUTH_FAILED", severity="warning", actor=addr, payload={"reason": "bad signature / expired nonce"}, anchor=False)
        raise HTTPException(401, {"code": "SIGNATURE_INVALID", "message": "Signature invalid, nonce expired, or nonce already used. Request a new challenge."})
    user = db.query(User).filter(User.wallet_address == addr).first()
    is_new = user is None
    if is_new:
        user = User(wallet_address=addr, did=user_did(addr), display_name=(body.display_name or f"User {addr[2:8]}"))
        db.add(user); db.commit()
        audit.record(db, "USER_REGISTERED", actor=addr, payload={"did": user.did}, anchor=False)
    elif body.display_name:
        user.display_name = body.display_name; db.commit()
    return {"token": auth.issue_token(user), "user": user_out(user), "is_new": is_new}


def user_out(u: User) -> dict:
    return {"id": u.id, "wallet_address": u.wallet_address, "did": u.did, "display_name": u.display_name, "role": u.role, "created_at": ser.iso(u.created_at)}


@router.get("/me", tags=["auth"])
def me(user: User = Depends(auth.get_current_user)):
    return user_out(user)


@router.patch("/me", tags=["auth"])
def patch_me(body: ProfileIn, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    user.display_name = body.display_name.strip(); db.commit()
    return user_out(user)


# ---------------- agents ----------------
@router.post("/agents", status_code=201, tags=["agents"])
def create_agent(body: AgentIn, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    a = agents.register_agent(db, user, name=body.name, description=body.description, kind=body.kind, capabilities=body.capabilities)
    return ser.agent_out(db, a, user.wallet_address, True)


@router.get("/agents", tags=["agents"])
def list_agents(scope: str = Query("all", pattern="^(all|mine)$"), status: str | None = Query(None, pattern="^(active|inactive)$"), q: str | None = None,
                capability: str | None = None, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    qs = db.query(Agent)
    if scope == "mine": qs = qs.filter(Agent.owner_wallet == user.wallet_address)
    if status: qs = qs.filter(Agent.status == status)
    rows = qs.order_by(Agent.registered_at.desc()).all()
    if q: rows = [a for a in rows if q.lower() in a.name.lower() or q.lower() in a.did.lower()]
    if capability: rows = [a for a in rows if capability in (a.capabilities or [])]
    return [ser.agent_out(db, a, user.wallet_address) for a in rows]


@router.get("/agents/discover", tags=["agents"])
def discover(capability: str, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    from ..services.interaction import discover_targets
    return [ser.agent_out(db, a, user.wallet_address) for a in discover_targets(db, capability)]


@router.get("/agents/{agent_id}", tags=["agents"])
def get_agent(agent_id: str, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    a = db.get(Agent, agent_id)
    if not a: raise HTTPException(404, "Agent not found")
    d = ser.agent_out(db, a, user.wallet_address, True)
    d["permissions"] = [ser.perm_out(db, p) for p in db.query(Permission).filter(Permission.agent_id == a.id).order_by(Permission.created_at.desc()).all()] if d["is_mine"] else []
    d["credentials"] = [ser.cred_out(db, c, full=False) for c in db.query(Credential).filter(Credential.agent_id == a.id).order_by(Credential.issued_at.desc()).all()]
    from ..blockchain.service import get_chain
    d["onchain"] = get_chain().agent_details(a.agent_key)
    return d


@router.patch("/agents/{agent_id}", tags=["agents"])
def patch_agent(agent_id: str, body: AgentPatch, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    return ser.agent_out(db, agents.update_agent(db, user, agent_id, name=body.name, description=body.description, capabilities=body.capabilities), user.wallet_address, True)


@router.post("/agents/{agent_id}/deactivate", tags=["agents"])
def deactivate(agent_id: str, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    return ser.agent_out(db, agents.deactivate_agent(db, user, agent_id), user.wallet_address, True)


@router.post("/agents/{agent_id}/chain-confirm", tags=["agents"])
def chain_confirm(agent_id: str, body: TxConfirmIn, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    return agents.confirm_onchain_registration(db, agents.get_owned_agent(db, user, agent_id), body.tx_hash)


@router.get("/agents/{agent_id}/qr", tags=["agents"])
def agent_qr(agent_id: str, db: Session = Depends(get_db)):
    """SVG QR code encoding a verification payload (agent DID + credential id). Public: anyone can verify an agent."""
    import qrcode, qrcode.image.svg
    a = db.get(Agent, agent_id)
    if not a: raise HTTPException(404, "Agent not found")
    c = agents.active_credential(db, a)
    payload = crypto.canonical_json({"trustmesh": 1, "did": a.did, "credential": c.credential_id if c else None, "verify": f"/api/credentials/verify-id/{c.id}" if c else None}).decode()
    img = qrcode.make(payload, image_factory=qrcode.image.svg.SvgPathImage, box_size=10)
    buf = io.BytesIO(); img.save(buf)
    return Response(buf.getvalue(), media_type="image/svg+xml")


@router.post("/agents/{agent_id}/api-keys", status_code=201, tags=["agents"])
def create_key(agent_id: str, body: ApiKeyIn, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    import secrets
    a = agents.get_owned_agent(db, user, agent_id)
    key = "tm_" + secrets.token_urlsafe(32)
    row = ApiKey(agent_id=a.id, owner_wallet=user.wallet_address, label=body.label, key_prefix=key[:10], key_hash=crypto.sha256_hex(key.encode())[2:])
    db.add(row); db.commit()
    audit.record(db, "API_KEY_CREATED", actor=user.wallet_address, subject_key=a.agent_key, payload={"agent": a.name, "prefix": row.key_prefix}, anchor=False)
    return {"id": row.id, "key": key, "prefix": row.key_prefix, "note": "Store this key now — it is shown only once."}


@router.get("/agents/{agent_id}/api-keys", tags=["agents"])
def list_keys(agent_id: str, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    a = agents.get_owned_agent(db, user, agent_id)
    return [{"id": k.id, "label": k.label, "prefix": k.key_prefix, "revoked": k.revoked, "created_at": ser.iso(k.created_at)} for k in db.query(ApiKey).filter(ApiKey.agent_id == a.id).all()]


@router.delete("/agents/{agent_id}/api-keys/{key_id}", tags=["agents"])
def revoke_key(agent_id: str, key_id: str, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    a = agents.get_owned_agent(db, user, agent_id)
    k = db.get(ApiKey, key_id)
    if not k or k.agent_id != a.id: raise HTTPException(404, "API key not found")
    k.revoked = True; db.commit()
    return {"revoked": True}


# ---------------- credentials ----------------
@router.get("/credentials", tags=["credentials"])
def list_credentials(agent_id: str | None = None, scope: str = "mine", user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    qs = db.query(Credential).join(Agent, Agent.id == Credential.agent_id)
    if scope == "mine": qs = qs.filter(Agent.owner_wallet == user.wallet_address)
    if agent_id: qs = qs.filter(Credential.agent_id == agent_id)
    return [ser.cred_out(db, c) for c in qs.order_by(Credential.issued_at.desc()).all()]


@router.post("/agents/{agent_id}/credentials", status_code=201, tags=["credentials"])
def issue(agent_id: str, body: CredentialIssueIn, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    a = agents.get_owned_agent(db, user, agent_id)
    if a.status != "active": raise HTTPException(409, "Agent is deactivated")
    c = vc.issue_credential(db, a, timedelta(hours=body.ttl_hours))
    audit.record(db, "CREDENTIAL_ISSUED", subject_key=a.agent_key, actor="issuer", payload={"credential_id": c.credential_id, "requested_by": user.wallet_address})
    return ser.cred_out(db, c)


@router.get("/credentials/{cid}", tags=["credentials"])
def get_credential(cid: str, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    c = db.get(Credential, cid)
    if not c: raise HTTPException(404, "Credential not found")
    return {**ser.cred_out(db, c), "verification": vc.verify_credential(db, c.payload)}


@router.get("/credentials/{cid}/download", tags=["credentials"])
def download_credential(cid: str, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    c = db.get(Credential, cid)
    if not c: raise HTTPException(404, "Credential not found")
    return JSONResponse(c.payload, headers={"Content-Disposition": f'attachment; filename="credential-{cid[:8]}.json"'})


@router.post("/credentials/{cid}/revoke", tags=["credentials"])
def revoke_credential(cid: str, body: RevokeIn, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    c = db.get(Credential, cid)
    if not c: raise HTTPException(404, "Credential not found")
    a = agents.get_owned_agent(db, user, c.agent_id)
    if c.status == "revoked": raise HTTPException(409, "Already revoked")
    c.status, c.revoked_at, c.revocation_reason = "revoked", datetime.now(timezone.utc), body.reason
    db.commit()
    audit.record(db, "CREDENTIAL_REVOKED", severity="warning", subject_key=a.agent_key, actor=user.wallet_address, payload={"credential_id": c.credential_id, "reason": body.reason})
    return ser.cred_out(db, c)


@router.post("/credentials/verify", tags=["credentials"])
def verify_credential_endpoint(body: VerifyCredentialIn, db: Session = Depends(get_db)):
    """Public verification endpoint (no auth): anyone can check a credential against TrustMesh's issuer + status registry."""
    res = vc.verify_credential(db, body.credential)
    audit.record(db, "CREDENTIAL_VERIFIED" if res["valid"] else "CREDENTIAL_VERIFICATION_FAILED", severity="info" if res["valid"] else "warning",
                 actor="public-verifier", payload={"credential_id": res["credential_id"], "status": res["status"]}, anchor=False)
    return res


@router.get("/credentials/verify-id/{cid}", tags=["credentials"])
def verify_by_id(cid: str, db: Session = Depends(get_db)):
    c = db.get(Credential, cid)
    if not c: raise HTTPException(404, "Credential not found")
    return vc.verify_credential(db, c.payload)


# ---------------- permissions ----------------
def _expiry(body) -> datetime:
    if getattr(body, "expires_at", None): return body.expires_at
    return datetime.now(timezone.utc) + timedelta(hours=body.expires_in_hours or 24)


@router.post("/permissions", status_code=201, tags=["permissions"])
def create_permission(body: PermissionIn, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    p = perms.create_permission(db, user, body.agent_id, actions=body.allowed_actions, purpose=body.purpose, restrictions=body.resource_restrictions,
                                max_spend=body.max_spend, expires_at=_expiry(body), requires_approval=body.requires_approval)
    return ser.perm_out(db, p)


@router.get("/permissions", tags=["permissions"])
def list_permissions(agent_id: str | None = None, state: str | None = None, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    qs = db.query(Permission).filter(Permission.owner_wallet == user.wallet_address)
    if agent_id: qs = qs.filter(Permission.agent_id == agent_id)
    out = [ser.perm_out(db, p) for p in qs.order_by(Permission.created_at.desc()).all()]
    return [p for p in out if not state or p["state"] == state]


@router.get("/permissions/{pid}", tags=["permissions"])
def get_permission(pid: str, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    return ser.perm_out(db, perms.get_owned_permission(db, user, pid))


@router.patch("/permissions/{pid}", tags=["permissions"])
def patch_permission(pid: str, body: PermissionPatch, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    p = perms.update_permission(db, user, pid, actions=body.allowed_actions, max_spend=body.max_spend,
                                expires_at=datetime.now(timezone.utc) + timedelta(hours=body.expires_in_hours), requires_approval=body.requires_approval)
    return ser.perm_out(db, p)


@router.post("/permissions/{pid}/revoke", tags=["permissions"])
def revoke_permission(pid: str, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    return ser.perm_out(db, perms.revoke_permission(db, user, pid))


@router.post("/permissions/check", tags=["permissions"])
def check_permission(body: PermissionCheckIn, user: User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    """Dry-run of the policy engine. No side effects."""
    a = db.get(Agent, body.agent_id)
    if not a: raise HTTPException(404, "Agent not found")
    d = policy.evaluate(db, a, body.action, body.amount, {"city": body.city} if body.city else {})
    return d.as_dict()
