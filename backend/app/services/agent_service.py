from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy.orm import Session
from ..models import Agent, Credential, Permission, User
from ..security import crypto
from ..identity import credentials as vc
from ..identity.did import agent_did
from ..blockchain.service import get_chain
from ..permissions.engine import ALL_ACTIONS
from ..models.models import new_id
from . import audit

SERVICE_CAPS = ["provide_hotel_info", "return_available_rooms", "provide_quotation", "accept_booking"]
DEFAULT_CAPS = {
    "personal_booking": ["search_hotels", "compare_prices", "request_booking"],
    "hotel_service": SERVICE_CAPS,
}


def identity_hash(did: str, public_key: str, owner_did: str, name: str) -> str:
    return crypto.sha256_hex(crypto.canonical_json({"did": did, "publicKey": public_key, "owner": owner_did, "name": name}))


def get_owned_agent(db: Session, user: User, agent_id: str) -> Agent:
    a = db.get(Agent, agent_id)
    if not a:
        raise HTTPException(404, "Agent not found")
    if a.owner_wallet != user.wallet_address:
        audit.record(db, "UNAUTHORIZED_OPERATION", severity="warning", subject_key=a.agent_key, actor=user.wallet_address,
                     payload={"operation": "agent_modify", "agent": a.name, "attempted_by": user.wallet_address, "owner": a.owner_wallet})
        raise HTTPException(403, {"code": "UNAUTHORIZED_OPERATION", "message": "Only the agent's owner wallet can perform this operation"})
    return a


def register_agent(db: Session, owner: User, *, name: str, description: str, kind: str, capabilities: list[str] | None) -> Agent:
    caps = capabilities if capabilities else DEFAULT_CAPS.get(kind)
    if not caps:
        raise HTTPException(422, "capabilities are required for custom agents")
    bad = [c for c in caps if c not in ALL_ACTIONS and c not in SERVICE_CAPS]
    if bad:
        raise HTTPException(422, f"Unknown capabilities: {bad}")
    if db.query(Agent).filter(Agent.owner_wallet == owner.wallet_address, Agent.name == name, Agent.status == "active").first():
        raise HTTPException(409, f"You already have an active agent named '{name}'")
    aid = new_id()
    priv, pub = crypto.generate_ed25519()
    agent = Agent(id=aid, agent_key=crypto.keccak_bytes32(f"trustmesh:agent:{aid}"), name=name, description=description, kind=kind,
                  did=agent_did(aid), owner_wallet=owner.wallet_address, owner_did=owner.did, public_key=pub,
                  encrypted_private_key=crypto.encrypt_private_key(priv), capabilities=sorted(set(caps)))
    agent.identity_hash = identity_hash(agent.did, pub, owner.did, name)
    db.add(agent); db.commit()
    chain = get_chain()
    if chain.can_sign_for(owner.wallet_address):
        r = chain.register_agent(owner.wallet_address, agent.agent_key, agent.did, agent.identity_hash)
        if r.get("ok"):
            agent.chain_tx_hash, agent.chain_status = r["tx_hash"], "recorded"; audit.save_tx(db, "agent_registry", r)
        else:
            agent.chain_status = "failed"
    else:
        agent.chain_status = "awaiting_owner_tx" if chain.available() else "pending"
    db.commit()
    audit.record(db, "AGENT_REGISTERED", subject_key=agent.agent_key, actor=owner.wallet_address,
                 payload={"agent": name, "did": agent.did, "kind": kind, "identity_hash": agent.identity_hash, "chain_tx": agent.chain_tx_hash})
    cred = vc.issue_credential(db, agent)
    audit.record(db, "CREDENTIAL_ISSUED", subject_key=agent.agent_key, actor="issuer", payload={"credential_id": cred.credential_id, "expires": cred.expires_at.isoformat()})
    return agent


def confirm_onchain_registration(db: Session, agent: Agent, tx_hash: str) -> dict:
    """For MetaMask-signed registrations: the client submits registerAgent itself, then we verify chain state (not the client's claim)."""
    chain = get_chain()
    tx = chain.get_tx(tx_hash)
    det = chain.agent_details(agent.agent_key)
    if not tx or tx["status"] != "success":
        raise HTTPException(422, "Transaction not found or reverted on-chain")
    if not det or det["owner"].lower() != agent.owner_wallet or det["identity_hash"].lower() != agent.identity_hash.lower():
        raise HTTPException(422, "On-chain agent record does not match this agent / owner")
    agent.chain_tx_hash, agent.chain_status = tx_hash, "recorded"
    from ..models import BlockchainTx
    from ..core.config import get_settings
    if not db.get(BlockchainTx, tx_hash):
        s = get_settings()
        db.add(BlockchainTx(tx_hash=tx_hash, kind="agent_registry", contract=tx["to"], contract_name="AgentRegistry", method="registerAgent", from_address=tx["from"],
                            block_number=tx["block_number"], gas_used=tx["gas_used"], status="success", network=s.network_name, chain_id=s.chain_id))
    db.commit()
    audit.record(db, "AGENT_CHAIN_CONFIRMED", subject_key=agent.agent_key, actor=agent.owner_wallet, payload={"tx_hash": tx_hash})
    return {"confirmed": True}


def update_agent(db: Session, user: User, agent_id: str, *, name: str | None, description: str | None, capabilities: list[str] | None) -> Agent:
    a = get_owned_agent(db, user, agent_id)
    if a.status != "active":
        raise HTTPException(409, "Agent is deactivated")
    changed = {}
    if name and name != a.name: changed["name"] = name; a.name = name
    if description is not None and description != a.description: a.description = description; changed["description"] = True
    if capabilities is not None:
        bad = [c for c in capabilities if c not in ALL_ACTIONS and c not in SERVICE_CAPS]
        if bad or not capabilities:
            raise HTTPException(422, f"Invalid capabilities: {bad or 'empty'}")
        removed = set(a.capabilities) - set(capabilities)
        a.capabilities = sorted(set(capabilities)); changed["capabilities"] = a.capabilities
        if removed:  # least privilege: narrowing capabilities also trims existing permissions
            for p in db.query(Permission).filter(Permission.agent_id == a.id, Permission.status == "active").all():
                p.allowed_actions = [x for x in p.allowed_actions if x not in removed] or p.allowed_actions
    if not changed:
        return a
    a.identity_hash = identity_hash(a.did, a.public_key, a.owner_did, a.name)
    chain = get_chain()
    if chain.can_sign_for(a.owner_wallet) and a.chain_status == "recorded":
        r = chain.update_agent(a.owner_wallet, a.agent_key, a.did, a.identity_hash)
        if r.get("ok"): audit.save_tx(db, "agent_registry", r)
    db.commit()
    audit.record(db, "AGENT_IDENTITY_UPDATED", subject_key=a.agent_key, actor=user.wallet_address, payload={"changes": changed, "identity_hash": a.identity_hash})
    if "capabilities" in changed or "name" in changed:  # signed claims changed → re-issue; revoke old credentials
        vc.revoke_credentials_for_agent(db, a.id, "superseded by identity update")
        db.commit()
        cred = vc.issue_credential(db, a)
        audit.record(db, "CREDENTIAL_ISSUED", subject_key=a.agent_key, actor="issuer", payload={"credential_id": cred.credential_id, "reason": "identity update"})
    return a


def deactivate_agent(db: Session, user: User, agent_id: str) -> Agent:
    a = get_owned_agent(db, user, agent_id)
    if a.status != "active":
        raise HTTPException(409, "Agent already deactivated")
    now = datetime.now(timezone.utc)
    chain = get_chain()
    for p in db.query(Permission).filter(Permission.agent_id == a.id, Permission.status == "active").all():
        p.status, p.revoked_at = "revoked", now
        if p.chain_status == "recorded" and chain.can_sign_for(a.owner_wallet):
            r = chain.revoke_permission(a.owner_wallet, p.permission_key)
            if r.get("ok"): audit.save_tx(db, "permission", r)
    n = vc.revoke_credentials_for_agent(db, a.id, "agent deactivated", now)
    a.status, a.deactivated_at = "inactive", now
    if a.chain_status == "recorded" and chain.can_sign_for(a.owner_wallet):
        r = chain.deactivate_agent(a.owner_wallet, a.agent_key)
        if r.get("ok"): audit.save_tx(db, "agent_registry", r)
    db.commit()
    audit.record(db, "AGENT_DEACTIVATED", severity="warning", subject_key=a.agent_key, actor=user.wallet_address,
                 payload={"agent": a.name, "credentials_revoked": n})
    return a


def active_credential(db: Session, agent: Agent) -> Credential | None:
    rows = db.query(Credential).filter(Credential.agent_id == agent.id).order_by(Credential.issued_at.desc()).all()
    now = datetime.now(timezone.utc)
    for r in rows:
        exp = r.expires_at if r.expires_at.tzinfo else r.expires_at.replace(tzinfo=timezone.utc)
        if r.status == "active" and exp > now:
            return r
    return rows[0] if rows else None


def agent_sign(agent: Agent, message: bytes) -> str:
    """The simulated agent runtime signs with its own key (decrypted only inside this call)."""
    return crypto.sign(crypto.decrypt_private_key(agent.encrypted_private_key), message)
