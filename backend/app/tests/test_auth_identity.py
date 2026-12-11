import copy
from datetime import timedelta
from eth_account import Account
from eth_account.messages import encode_defunct
from .conftest import login, hdr


def test_health(client):
    assert client.get("/api/health").json()["status"] == "ok"


def test_wallet_login_and_me(client, alice):
    me = client.get("/api/me", headers=hdr(alice)).json()
    assert me["wallet_address"] == alice["_addr"] and me["did"].startswith("did:pkh:eip155:")


def test_wrong_signer_rejected(client):
    victim = Account.create(); attacker = Account.create()
    n = client.post("/api/auth/nonce", json={"address": victim.address}).json()
    sig = attacker.sign_message(encode_defunct(text=n["message"])).signature.hex()
    r = client.post("/api/auth/verify", json={"address": victim.address, "signature": "0x" + sig.removeprefix("0x")})
    assert r.status_code == 401 and r.json()["detail"]["code"] == "SIGNATURE_INVALID"


def test_nonce_single_use(client):
    a = Account.create()
    n = client.post("/api/auth/nonce", json={"address": a.address}).json()
    sig = "0x" + a.sign_message(encode_defunct(text=n["message"])).signature.hex().removeprefix("0x")
    assert client.post("/api/auth/verify", json={"address": a.address, "signature": sig}).status_code == 200
    assert client.post("/api/auth/verify", json={"address": a.address, "signature": sig}).status_code == 401  # replay


def test_invalid_address_and_missing_token(client):
    assert client.post("/api/auth/nonce", json={"address": "0x123"}).status_code == 422
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def _agent(client, h, name="CredAgent"):
    r = client.post("/api/agents", json={"name": name, "kind": "custom", "capabilities": ["search_hotels", "compare_prices"]}, headers=hdr(h))
    assert r.status_code == 201, r.text
    return r.json()


def test_register_agent_issues_verifiable_credential(client, alice):
    a = _agent(client, alice, "CredAgent1")
    assert a["identity_status"] == "VERIFIED" and a["did"].startswith("did:trustmesh:agent:")
    creds = client.get("/api/credentials", params={"agent_id": a["id"]}, headers=hdr(alice)).json()
    assert len(creds) == 1 and creds[0]["credential"]["proof"]["proofValue"]
    assert client.post("/api/credentials/verify", json={"credential": creds[0]["credential"]}).json()["status"] == "VERIFIED"


def test_duplicate_agent_name_conflict(client, alice):
    _agent(client, alice, "DupAgent")
    r = client.post("/api/agents", json={"name": "DupAgent", "kind": "custom", "capabilities": ["search_hotels"]}, headers=hdr(alice))
    assert r.status_code == 409


def test_tampered_credential_fails(client, alice):
    a = _agent(client, alice, "TamperAgent")
    cred = client.get("/api/credentials", params={"agent_id": a["id"]}, headers=hdr(alice)).json()[0]["credential"]
    forged = copy.deepcopy(cred); forged["credentialSubject"]["capabilities"].append("request_payment")
    assert client.post("/api/credentials/verify", json={"credential": forged}).json()["status"] == "INVALID_SIGNATURE"
    forged2 = copy.deepcopy(cred); forged2["expirationDate"] = "2099-01-01T00:00:00Z"
    assert client.post("/api/credentials/verify", json={"credential": forged2}).json()["status"] == "INVALID_SIGNATURE"
    forged3 = copy.deepcopy(cred); forged3["credentialSubject"]["owner"] = "did:pkh:eip155:31337:0xattacker"
    assert client.post("/api/credentials/verify", json={"credential": forged3}).json()["status"] == "INVALID_SIGNATURE"
    garbage = {"id": "x"}
    assert client.post("/api/credentials/verify", json={"credential": garbage}).json()["status"] == "INVALID_SIGNATURE"


def test_expired_unknown_issuer_revoked_invalid_subject(client, alice):
    from app.core.database import SessionLocal
    from app.models import Agent
    from app.identity import credentials as vc
    from app.security import crypto
    a = _agent(client, alice, "StatusAgent")
    with SessionLocal() as db:
        ag = db.get(Agent, a["id"])
        expired = vc.issue_credential(db, ag, ttl=timedelta(seconds=-1), persist=False).payload
        assert vc.verify_credential(db, expired)["status"] == "EXPIRED"
        # unknown issuer: validly self-signed by a key that is not in the trusted registry
        priv, pub = crypto.generate_ed25519()
        doc = copy.deepcopy(expired); doc.pop("proof"); doc["issuer"] = "did:trustmesh:issuer:rogue"
        doc["proof"] = {"proofValue": crypto.sign(priv, crypto.canonical_json(doc))}
        assert vc.verify_credential(db, doc)["status"] == "UNKNOWN_ISSUER"
        # invalid subject: genuinely signed by the real issuer, but subject is not a registered agent
        issuer = crypto.load_or_create_issuer()
        ghost = copy.deepcopy(expired); ghost.pop("proof")
        ghost["credentialSubject"]["id"] = "did:trustmesh:agent:ghost"; ghost["expirationDate"] = "2099-01-01T00:00:00Z"; ghost["id"] = "urn:uuid:ghost"
        ghost["proof"] = {"proofValue": crypto.sign(issuer["private_key"], crypto.canonical_json(ghost))}
        # signed by real issuer but unknown to its status registry → UNKNOWN_CREDENTIAL (cannot be treated as valid)
        assert vc.verify_credential(db, ghost)["status"] in ("UNKNOWN_CREDENTIAL", "INVALID_SUBJECT")
    # revoked
    cred = client.get("/api/credentials", params={"agent_id": a["id"]}, headers=hdr(alice)).json()[0]
    assert client.post(f"/api/credentials/{cred['id']}/revoke", json={"reason": "test"}, headers=hdr(alice)).status_code == 200
    assert client.post("/api/credentials/verify", json={"credential": cred["credential"]}).json()["status"] == "REVOKED"


def test_invalid_subject_owner_mismatch(client, alice):
    """Subject binding: a credential whose public key no longer matches the registry is rejected."""
    from app.core.database import SessionLocal
    from app.models import Agent
    from app.identity import credentials as vc
    from app.security import crypto
    a = _agent(client, alice, "SubjectAgent")
    cred = client.get("/api/credentials", params={"agent_id": a["id"]}, headers=hdr(alice)).json()[0]["credential"]
    with SessionLocal() as db:
        ag = db.get(Agent, a["id"]); orig = ag.public_key
        ag.public_key = crypto.generate_ed25519()[1]; db.commit()       # simulate registry/key mismatch
        assert vc.verify_credential(db, cred)["status"] == "INVALID_SUBJECT"
        ag.public_key = orig; db.commit()
        assert vc.verify_credential(db, cred)["status"] == "VERIFIED"


def test_only_owner_can_issue_or_revoke(client, alice, mallory):
    a = _agent(client, alice, "OwnedAgent")
    r = client.post(f"/api/agents/{a['id']}/credentials", json={"ttl_hours": 5}, headers=hdr(mallory))
    assert r.status_code == 403 and r.json()["detail"]["code"] == "UNAUTHORIZED_OPERATION"
    assert client.post(f"/api/agents/{a['id']}/deactivate", headers=hdr(mallory)).status_code == 403
