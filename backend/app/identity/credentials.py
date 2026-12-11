"""Verifiable-credential issuance and verification (simplified W3C VC data model, Ed25519 signatures)."""
from datetime import datetime, timedelta, timezone
import uuid, copy
from sqlalchemy.orm import Session
from ..models import Agent, Credential, TrustedIssuer
from ..security import crypto
from ..core.config import get_settings

PROOF_TYPE = "Ed25519Signature-TrustMeshSimplified"
VC_CONTEXT = ["https://www.w3.org/2018/credentials/v1", "https://trustmesh.local/contexts/agent-identity/v1"]


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def ensure_issuer(db: Session) -> dict:
    issuer = crypto.load_or_create_issuer()
    if not db.get(TrustedIssuer, issuer["did"]):
        db.add(TrustedIssuer(did=issuer["did"], name=issuer["name"], public_key=issuer["public_key"]))
        db.commit()
    return issuer


def issue_credential(db: Session, agent: Agent, ttl: timedelta | None = None, now: datetime | None = None,
                     *, persist: bool = True) -> Credential:
    """Create + sign an AgentIdentityCredential. `ttl` may be negative ONLY via the demo lab (creates a
    backdated, already-expired credential used to demonstrate EXPIRED handling)."""
    issuer = ensure_issuer(db)
    now = (now or datetime.now(timezone.utc)).replace(microsecond=0)
    ttl = ttl if ttl is not None else timedelta(hours=get_settings().credential_default_ttl_hours)
    issued = now if ttl.total_seconds() > 0 else now + ttl - timedelta(hours=1)
    cred_id = f"urn:uuid:{uuid.uuid4()}"
    doc = {
        "@context": VC_CONTEXT,
        "id": cred_id,
        "type": ["VerifiableCredential", "AgentIdentityCredential"],
        "issuer": issuer["did"],
        "issuanceDate": _iso(issued),
        "expirationDate": _iso(now + ttl),
        "credentialSubject": {
            "id": agent.did,
            "agentName": agent.name,
            "agentKind": agent.kind,
            "owner": agent.owner_did,
            "ownerWallet": agent.owner_wallet,
            "publicKey": agent.public_key,
            "capabilities": sorted(agent.capabilities),
        },
    }
    signature = crypto.sign(issuer["private_key"], crypto.canonical_json(doc))
    doc["proof"] = {
        "type": PROOF_TYPE,
        "created": _iso(now),
        "verificationMethod": f"{issuer['did']}#key-1",
        "proofPurpose": "assertionMethod",
        "proofValue": signature,
    }
    cred = Credential(
        credential_id=cred_id, agent_id=agent.id, issuer_did=issuer["did"], subject_did=agent.did,
        payload=doc, status="active", issued_at=issued, expires_at=now + ttl,
    )
    if persist:
        db.add(cred)
        db.commit()
    return cred


def _check(name: str, passed: bool, detail: str) -> dict:
    return {"name": name, "passed": passed, "detail": detail}


def verify_credential(db: Session, credential: dict, now: datetime | None = None) -> dict:
    """Independent verification. Never trusts the presenter: signature, issuer, expiry, revocation and
    subject binding are each checked against TrustMesh's own records.
    Statuses: VERIFIED | INVALID_SIGNATURE | EXPIRED | REVOKED | UNKNOWN_ISSUER | INVALID_SUBJECT | UNKNOWN_CREDENTIAL"""
    now = now or datetime.now(timezone.utc)
    checks: list[dict] = []

    def result(status: str, agent_id: str | None = None):
        return {
            "status": status, "valid": status == "VERIFIED", "checks": checks,
            "credential_id": (credential or {}).get("id"), "issuer": (credential or {}).get("issuer"),
            "subject": ((credential or {}).get("credentialSubject") or {}).get("id"), "agent_id": agent_id,
            "verified_at": _iso(now),
        }

    # 0. structure
    try:
        proof = credential["proof"]; subject = credential["credentialSubject"]
        issuer_did = credential["issuer"]; exp = _parse(credential["expirationDate"]); _parse(credential["issuanceDate"])
        sig = proof["proofValue"]; subject_did = subject["id"]
    except Exception:
        checks.append(_check("structure", False, "Credential is malformed or missing proof/subject/dates"))
        return result("INVALID_SIGNATURE")
    checks.append(_check("structure", True, "Required fields present"))

    # 1. trusted issuer
    issuer = db.get(TrustedIssuer, issuer_did)
    if not issuer:
        checks.append(_check("issuer", False, f"Issuer {issuer_did} is not in the trusted issuer registry"))
        return result("UNKNOWN_ISSUER")
    checks.append(_check("issuer", True, f"Issuer {issuer_did} is trusted"))

    # 2. signature over canonical(credential without proof)
    unsigned = copy.deepcopy(credential); unsigned.pop("proof", None)
    if not crypto.verify(issuer.public_key, crypto.canonical_json(unsigned), sig):
        checks.append(_check("signature", False, "Ed25519 signature does not match credential contents (tampered or forged)"))
        return result("INVALID_SIGNATURE")
    checks.append(_check("signature", True, "Ed25519 signature valid"))

    # 3. expiry
    if now >= exp:
        checks.append(_check("expiry", False, f"Expired at {credential['expirationDate']}"))
        return result("EXPIRED")
    checks.append(_check("expiry", True, f"Valid until {credential['expirationDate']}"))

    # 4. revocation / status registry
    row = db.query(Credential).filter(Credential.credential_id == credential["id"]).first()
    if not row:
        checks.append(_check("revocation", False, "Credential id not found in the issuer's status registry"))
        return result("UNKNOWN_CREDENTIAL")
    if row.status == "revoked":
        checks.append(_check("revocation", False, f"Revoked at {_iso(row.revoked_at) if row.revoked_at else 'unknown time'}"))
        return result("REVOKED", row.agent_id)
    checks.append(_check("revocation", True, "Not revoked"))

    # 5. subject binding: DID, public key, owner must match the registry, and agent must be active
    agent = db.query(Agent).filter(Agent.did == subject_did).first()
    if not agent:
        checks.append(_check("subject", False, f"Subject {subject_did} is not a registered agent"))
        return result("INVALID_SUBJECT")
    problems = []
    if agent.public_key != subject.get("publicKey"): problems.append("public key mismatch")
    if agent.owner_did != subject.get("owner"): problems.append("owner mismatch")
    if agent.status != "active": problems.append("agent is deactivated")
    if problems:
        checks.append(_check("subject", False, "; ".join(problems)))
        return result("INVALID_SUBJECT", agent.id)
    checks.append(_check("subject", True, f"Bound to registered agent '{agent.name}' owned by {agent.owner_did}"))
    return result("VERIFIED", agent.id)


def revoke_credentials_for_agent(db: Session, agent_id: str, reason: str, now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    n = 0
    for c in db.query(Credential).filter(Credential.agent_id == agent_id, Credential.status == "active").all():
        c.status, c.revoked_at, c.revocation_reason = "revoked", now, reason
        n += 1
    return n


# ---- proof of possession: the presenter must sign a fresh challenge with the agent's own key ----
def new_challenge() -> str:
    return uuid.uuid4().hex


def challenge_message(nonce: str, verifier: str) -> bytes:
    return crypto.canonical_json({"purpose": "trustmesh-pop", "nonce": nonce, "verifier": verifier})


def verify_possession(credential: dict, nonce: str, verifier: str, signature_b64: str) -> bool:
    pub = (credential.get("credentialSubject") or {}).get("publicKey", "")
    return bool(pub) and crypto.verify(pub, challenge_message(nonce, verifier), signature_b64)
