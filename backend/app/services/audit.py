"""Tamper-evident audit log: every event is hash-chained (prev_hash) and its hash is anchored on-chain.
Only hashes + a coarse event type + a pseudonymous subject id go on-chain. No personal data."""
from datetime import datetime, timezone
from sqlalchemy import func
from sqlalchemy.orm import Session
from ..models import AuditEvent, BlockchainTx
from ..security import crypto
from ..blockchain.service import get_chain
from ..core.config import get_settings

GENESIS = "0x" + "00" * 32


def _hash_input(seq, event_type, severity, subject_id, actor, payload, prev_hash, created_at_iso) -> bytes:
    return crypto.canonical_json({"seq": seq, "type": event_type, "severity": severity, "subject": subject_id, "actor": actor,
                                  "payload": payload, "prev": prev_hash, "ts": created_at_iso})


def record(db: Session, event_type: str, *, severity: str = "info", subject_key: str = "", actor: str = "system",
           payload: dict | None = None, anchor: bool = True) -> AuditEvent:
    payload = payload or {}
    import re
    if subject_key and not re.fullmatch(r"0x[0-9a-fA-F]{64}", subject_key):
        subject_key = crypto.keccak_bytes32(subject_key)   # contracts only accept bytes32 subjects
    last = db.query(AuditEvent).order_by(AuditEvent.seq.desc()).first()
    seq = (last.seq + 1) if last else 1
    prev = last.event_hash if last else GENESIS
    now = datetime.now(timezone.utc).replace(microsecond=0)
    ev_hash = crypto.sha256_hex(_hash_input(seq, event_type, severity, subject_key, actor, payload, prev, now.isoformat()))
    ev = AuditEvent(seq=seq, event_type=event_type, severity=severity, subject_id=subject_key, actor=actor, payload=payload,
                    prev_hash=prev, event_hash=ev_hash, created_at=now, chain_status="pending")
    db.add(ev); db.flush()
    chain = get_chain()
    if not anchor or not get_settings().chain_enabled:
        ev.chain_status = "disabled"
    elif not chain.available():
        ev.chain_status = "pending"   # honest: not yet anchored; /audit/sync retries
    else:
        _anchor(db, ev)
    db.commit()
    return ev


def _anchor(db: Session, ev: AuditEvent) -> bool:
    chain = get_chain()
    try:
        r = chain.record_audit(ev.event_hash, ev.subject_id or "0x" + "00" * 32, ev.event_type)
    except Exception as e:  # anchoring must never break a request; the event stays pending and is retried by /audit/sync
        r = {"ok": False, "error": f"anchor_exception:{type(e).__name__}"}
    if r.get("ok"):
        ev.chain_status, ev.tx_hash, ev.block_number = "recorded", r["tx_hash"], r["block_number"]
        _save_tx(db, "audit", r)
        return True
    ev.chain_status = "failed" if r.get("error") not in ("chain_unavailable",) else "pending"
    return False


def _save_tx(db: Session, kind: str, r: dict):
    if r.get("tx_hash") and not db.get(BlockchainTx, r["tx_hash"]):
        s = get_settings()
        db.add(BlockchainTx(tx_hash=r["tx_hash"], kind=kind, contract=r["contract"], contract_name=r["contract_name"], method=r["method"],
                            from_address=r["from"], block_number=r["block_number"], gas_used=r.get("gas_used", 0),
                            status="success" if r.get("ok") else "reverted", network=s.network_name, chain_id=s.chain_id))


def save_tx(db: Session, kind: str, r: dict):
    _save_tx(db, kind, r)


def sync_pending(db: Session, limit: int = 100) -> dict:
    if not get_chain().available():
        return {"synced": 0, "remaining": db.query(AuditEvent).filter(AuditEvent.chain_status.in_(["pending", "failed"])).count(), "chain": "unavailable"}
    n = 0
    for ev in db.query(AuditEvent).filter(AuditEvent.chain_status.in_(["pending", "failed"])).order_by(AuditEvent.seq).limit(limit).all():
        if _anchor(db, ev):
            n += 1
    db.commit()
    return {"synced": n, "remaining": db.query(AuditEvent).filter(AuditEvent.chain_status.in_(["pending", "failed"])).count(), "chain": "ok"}


def verify_chain(db: Session) -> dict:
    """Recompute every hash and link. Any edit/deletion in the DB breaks the chain."""
    prev, problems, n = GENESIS, [], 0
    for ev in db.query(AuditEvent).order_by(AuditEvent.seq).all():
        n += 1
        created = ev.created_at if ev.created_at.tzinfo else ev.created_at.replace(tzinfo=timezone.utc)
        expect = crypto.sha256_hex(_hash_input(ev.seq, ev.event_type, ev.severity, ev.subject_id, ev.actor, ev.payload, ev.prev_hash, created.isoformat()))
        if ev.prev_hash != prev: problems.append({"seq": ev.seq, "problem": "prev_hash does not match previous event (event removed or reordered)"})
        if ev.event_hash != expect: problems.append({"seq": ev.seq, "problem": "event contents do not match stored hash (record modified)"})
        prev = ev.event_hash
    return {"events": n, "intact": not problems, "problems": problems, "head": prev}


def verify_event_on_chain(db: Session, event_id: str) -> dict:
    ev = db.get(AuditEvent, event_id)
    if not ev:
        return {"found": False}
    created = ev.created_at if ev.created_at.tzinfo else ev.created_at.replace(tzinfo=timezone.utc)
    recomputed = crypto.sha256_hex(_hash_input(ev.seq, ev.event_type, ev.severity, ev.subject_id, ev.actor, ev.payload, ev.prev_hash, created.isoformat()))
    onchain = get_chain().verify_audit(ev.event_hash)
    return {"found": True, "seq": ev.seq, "event_hash": ev.event_hash, "local_hash_matches": recomputed == ev.event_hash, "onchain": onchain,
            "verified": bool(recomputed == ev.event_hash and onchain.get("exists"))}
