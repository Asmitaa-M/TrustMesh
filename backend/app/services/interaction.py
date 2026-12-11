"""Agent-to-agent interaction orchestrator + human approval.
Order of authority (highest first): credential verification → ownership → capabilities → policy engine →
deterministic risk rules → human approval. LLMs are never in this chain."""
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException
from sqlalchemy.orm import Session
from ..models import Agent, ApprovalRequest, Booking, Credential, Interaction, Permission, RiskAssessment
from ..identity import credentials as vc
from ..permissions import engine as policy
from ..permissions.engine import SERVICE_FOR_ACTION, SENSITIVE_ACTIONS, ACTION_LABELS
from ..risk import engine as risk
from ..agents import hotel_service
from ..core.config import get_settings
from . import audit, llm
from .agent_service import active_credential, agent_sign

DECISION_LABELS = {
    "AUTHORIZED": "AUTHORIZED", "PENDING_APPROVAL": "AWAITING HUMAN APPROVAL",
    "SPEND_LIMIT_EXCEEDED": "REJECTED BY POLICY ENGINE", "BUDGET_EXHAUSTED": "REJECTED BY POLICY ENGINE", "ACTION_NOT_ALLOWED": "REJECTED BY POLICY ENGINE",
    "NO_PERMISSION": "REJECTED BY POLICY ENGINE", "OUTSIDE_CAPABILITIES": "REJECTED BY POLICY ENGINE", "RESOURCE_RESTRICTED": "REJECTED BY POLICY ENGINE",
    "UNKNOWN_ACTION": "REJECTED BY POLICY ENGINE", "AGENT_INACTIVE": "AGENT DEACTIVATED. ACCESS BLOCKED.",
    "INVALID_SIGNATURE": "INVALID SIGNATURE. ACCESS BLOCKED.", "EXPIRED": "EXPIRED. ACCESS BLOCKED.", "REVOKED": "REVOKED. ACCESS BLOCKED.",
    "UNKNOWN_ISSUER": "UNKNOWN ISSUER. ACCESS BLOCKED.", "INVALID_SUBJECT": "INVALID SUBJECT. ACCESS BLOCKED.", "UNKNOWN_CREDENTIAL": "UNKNOWN CREDENTIAL. ACCESS BLOCKED.",
    "POSSESSION_FAILED": "PROOF OF POSSESSION FAILED. ACCESS BLOCKED.", "NOT_OWNER": "UNAUTHORIZED OPERATION", "TARGET_CAPABILITY": "TARGET CANNOT SERVE REQUEST",
    "NO_TARGET_FOUND": "NO MATCHING AGENT FOUND", "RISK_BLOCKED": "BLOCKED BY RISK RULES", "HUMAN_REJECTED": "REJECTED BY HUMAN OWNER",
    "STALE_AUTHORIZATION": "STALE AUTHORIZATION BLOCKED",
}


def requester_key(db: Session, ap) -> str:
    a = db.get(Agent, ap.agent_id)
    return a.agent_key if a else ""


def label(code: str) -> str:
    if code.startswith("ONCHAIN_"):
        return "BLOCKED BY ON-CHAIN PERMISSION CONTRACT"
    return DECISION_LABELS.get(code, code)


def _now():
    return datetime.now(timezone.utc)


def _aware(dt):
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


class Trace:
    def __init__(self):
        self.steps: list[dict] = []

    def add(self, actor: str, to: str, kind: str, title: str, detail: str = "", status: str = "ok", data: dict | None = None):
        self.steps.append({"n": len(self.steps) + 1, "actor": actor, "to": to, "kind": kind, "title": title, "detail": detail, "status": status,
                           "ts": _now().strftime("%H:%M:%S"), "data": data or {}})


def discover_targets(db: Session, capability: str) -> list[Agent]:
    return [a for a in db.query(Agent).filter(Agent.status == "active").all() if capability in (a.capabilities or [])]


def _verify_party(db: Session, trace: Trace, who: Agent, other: Agent, presented: dict | None, role: str, with_possession: bool) -> dict:
    """Verify an agent's credential (as presented) and optionally proof-of-possession of the subject key."""
    cred_row = active_credential(db, who)
    cred = presented if presented is not None else (cred_row.payload if cred_row else None)
    if cred is None:
        trace.add(who.name, "TrustMesh", "CREDENTIAL_PRESENTED", f"{who.name} has no credential", "", "fail")
        return {"status": "INVALID_SUBJECT", "valid": False, "checks": [{"name": "credential", "passed": False, "detail": "No credential available"}], "credential_id": None}
    forged_note = " (credential supplied by caller)" if presented is not None else ""
    trace.add(who.name, "TrustMesh", "CREDENTIAL_PRESENTED", f"{who.name} presents its identity credential{forged_note}", f"credential {cred.get('id', '?')[:22]}…", "info")
    res = vc.verify_credential(db, cred)
    trace.add("TrustMesh", who.name, "CREDENTIAL_VERIFIED", f"Credential {res['status'].replace('_', ' ')}",
              "; ".join(f"{c['name']}: {'✓' if c['passed'] else '✗'} {c['detail']}" for c in res["checks"]),
              "ok" if res["valid"] else "fail", {"checks": res["checks"], "status": res["status"]})
    if res["valid"] and with_possession:
        nonce = vc.new_challenge()
        sig = agent_sign(who, vc.challenge_message(nonce, other.did))
        ok = vc.verify_possession(cred, nonce, other.did, sig)
        trace.add("TrustMesh", who.name, "PROOF_OF_POSSESSION", f"{who.name} signs a fresh challenge with its own key",
                  "Fresh nonce signed and verified against the credential's public key" if ok else "Signature over fresh nonce did not verify", "ok" if ok else "fail")
        if not ok:
            res = {**res, "status": "POSSESSION_FAILED", "valid": False}
    return res


def run(db: Session, *, requester: Agent, target: Agent | None, action: str, amount: int = 0, params: dict | None = None,
        acting_wallet: str, requester_credential: dict | None = None, target_credential: dict | None = None) -> Interaction:
    params = params or {}
    t = Trace()
    me = requester.name
    # ---- 1. discovery
    if target is None:
        cap = SERVICE_FOR_ACTION.get(action)
        cands = [a for a in db.query(Agent).filter(Agent.status == "active").all() if cap in (a.capabilities or []) and a.id != requester.id]
        t.add(me, "Agent directory", "DISCOVER", f"{me} searches the directory for capability '{cap}'", f"{len(cands)} candidate agent(s) found", "ok" if cands else "fail")
        target = cands[0] if cands else None
    else:
        t.add(me, "Agent directory", "DISCOVER", f"{me} discovers {target.name}", f"capabilities: {', '.join(target.capabilities)}", "ok")
    it = Interaction(requester_agent_id=requester.id, target_agent_id=(target.id if target else requester.id), owner_wallet=acting_wallet, action=action, amount=amount, params=params)
    db.add(it); db.flush()

    blocked: tuple[str, str] | None = None
    cred_statuses: list[str] = []
    rq_res = tq_res = None
    if target is None:
        blocked = ("NO_TARGET_FOUND", "No active agent offers the required service")
    else:
        t.add(me, target.name, "IDENTITY_REQUEST", f"{me} requests {target.name}'s identity", "", "info")
        # ---- 2/3. mutual credential verification
        tq_res = _verify_party(db, t, target, requester, target_credential, "target", with_possession=True)
        rq_res = _verify_party(db, t, requester, target, requester_credential, "requester", with_possession=requester_credential is None)
        cred_statuses = [tq_res["status"], rq_res["status"]]
        for who, res in ((requester, rq_res), (target, tq_res)):
            if not res["valid"] and not blocked:
                blocked = (res["status"], f"{who.name}'s credential failed verification: {res['status']}")
        # ---- 4. ownership + service capability
        if requester.owner_wallet != acting_wallet:
            t.add("TrustMesh", me, "OWNER_CHECK", "Requester is not owned by the acting wallet", f"owner={requester.owner_wallet}", "fail")
            blocked = blocked or ("NOT_OWNER", "Acting wallet does not own the requesting agent")
        else:
            t.add("TrustMesh", me, "OWNER_CHECK", f"Owner relationship confirmed: {requester.owner_did}",
                  f"{target.name} is operated by {target.owner_did} (distinct owner)" if target.owner_wallet != requester.owner_wallet else f"{target.name} has the same owner", "ok")
        need = SERVICE_FOR_ACTION.get(action)
        if action in SERVICE_FOR_ACTION and need not in (target.capabilities or []):
            t.add("TrustMesh", target.name, "CAPABILITY_CHECK", f"{target.name} does not declare '{need}'", "", "fail")
            blocked = blocked or ("TARGET_CAPABILITY", f"{target.name} cannot serve '{action}'")
        else:
            t.add("TrustMesh", target.name, "CAPABILITY_CHECK", f"{target.name} declares '{need}'", "", "ok")

    # ---- 5. policy engine (always evaluated so the audit trail shows why)
    resource = {"city": params.get("city")} if params.get("city") else {}
    if params.get("data_field"): resource["data_field"] = params["data_field"]
    now = _now()
    pol = policy.evaluate(db, requester, action, amount, resource, now)
    t.add(me, "Policy engine", "PERMISSION_CHECK", f"Policy engine evaluates '{ACTION_LABELS.get(action, action)}'" + (f" for ₹{amount:,}" if amount else ""),
          (f"{pol.reason}" + (f" (limit ₹{pol.limit:,}, spent ₹{pol.details.get('spent', 0):,})" if pol.permission else "")), "ok" if pol.allowed else "fail", pol.as_dict())
    if not pol.allowed and not blocked:
        blocked = (pol.code, pol.reason)

    # ---- 6. risk (deterministic score; optional LLM wording)
    rk = risk.assess(db, agent=requester, action=action, amount=amount, policy=pol, credential_statuses=[s for s in cred_statuses], now=now)
    if rk["score"] > 0 and llm.enabled():
        txt = llm.explain_risk({"action": action, "amount": amount, "score": rk["score"], "anomalies": rk["anomalies"], "recommended_action": rk["recommended_action"]})
        if txt: rk["explanation"], rk["explanation_source"] = txt, "llm"
    ra = risk.persist(db, it.id, requester.id, rk)
    t.add("Risk engine", me, "RISK_ASSESSMENT", f"Risk {rk['score']}/100 — {rk['category']}", rk["explanation"], "ok" if rk["score"] < 50 else "fail" if rk["score"] >= 75 else "info", {"anomalies": rk["anomalies"]})
    if not blocked and rk["score"] >= 75:
        blocked = ("RISK_BLOCKED", "Deterministic risk rules classify this request as CRITICAL")

    # ---- 7. decision
    it.steps = t.steps
    s = get_settings()
    if blocked:
        code, why = blocked
        it.status, it.decision_code, it.decision_reason = "REJECTED", code, why
        t.add("TrustMesh", me, "DECISION", label(code), why, "fail")
        _adjust_reputation(requester, -15 if rk["score"] >= 75 else -5)
        audit.record(db, "INTERACTION_REJECTED", severity="critical" if rk["score"] >= 75 else "warning", subject_key=requester.agent_key, actor=requester.did,
                     payload={"interaction": it.id, "action": action, "amount": amount, "code": code, "reason": why, "risk": rk["score"], "target": target.did if target else None})
        if rk["category"] in ("HIGH", "CRITICAL"):
            audit.record(db, "SECURITY_ALERT", severity="critical" if rk["category"] == "CRITICAL" else "warning", subject_key=requester.agent_key, actor="risk-engine",
                         payload={"interaction": it.id, "score": rk["score"], "category": rk["category"], "anomalies": [a["rule"] for a in rk["anomalies"]]})
    elif pol.requires_approval or rk["score"] >= 50:
        ap = ApprovalRequest(interaction_id=it.id, agent_id=requester.id, permission_id=pol.permission.id, owner_wallet=requester.owner_wallet, operation=action, amount=amount,
                             spending_limit=pol.limit, risk_score=rk["score"], expires_at=now + timedelta(minutes=s.approval_ttl_minutes),
                             summary={"requester": requester.name, "requester_did": requester.did, "target": target.name, "target_did": target.did,
                                      "requester_credential": rq_res["status"], "target_credential": tq_res["status"], "credential_ids": [rq_res.get("credential_id"), tq_res.get("credential_id")],
                                      "permission_status": "active", "permission_id": pol.permission.id, "params": params, "risk": {"score": rk["score"], "category": rk["category"], "explanation": rk["explanation"]},
                                      "reason": f"'{ACTION_LABELS.get(action, action)}' is a sensitive action and permission requires human approval" if pol.requires_approval else "Elevated risk score requires human approval"})
        db.add(ap)
        it.status, it.decision_code, it.decision_reason = "PENDING_APPROVAL", "PENDING_APPROVAL", "Waiting for the owner's approval"
        t.add("TrustMesh", "Owner", "APPROVAL_REQUESTED", "Sensitive operation — owner approval required", f"Approval expires in {s.approval_ttl_minutes} min", "pending")
        db.flush()
        audit.record(db, "APPROVAL_REQUESTED", subject_key=requester.agent_key, actor=requester.did, payload={"interaction": it.id, "approval": ap.id, "action": action, "amount": amount})
    else:
        it.decision_code, it.decision_reason = "AUTHORIZED", "All checks passed"
        t.add("TrustMesh", me, "DECISION", "AUTHORIZED", "Credential, ownership, policy and risk checks passed", "ok")
        it.steps = t.steps
        result = _execute(db, it, requester, target, pol.permission, t)
        it.status = "EXECUTED" if result.get("ok", True) else "REJECTED"
        it.result = result
        _adjust_reputation(requester, +1)
        audit.record(db, "INTERACTION_AUTHORIZED", subject_key=requester.agent_key, actor=requester.did, payload={"interaction": it.id, "action": action, "amount": amount, "risk": rk["score"]},
                     anchor=action in SENSITIVE_ACTIONS)
    it.steps = list(t.steps)
    db.commit()
    return it


def _adjust_reputation(agent: Agent, delta: int):
    agent.reputation_score = max(0, min(100, (agent.reputation_score or 50) + delta))


def _execute(db: Session, it: Interaction, requester: Agent, target: Agent, perm: Permission, t: Trace) -> dict:
    a, p = it.action, it.params or {}
    t.add(target.name, requester.name, "EXECUTE", f"{target.name} executes '{ACTION_LABELS.get(a, a)}'", "", "info")
    if a == "search_hotels":
        res = hotel_service.search(p.get("city", "Bhubaneswar"), p.get("max_price"))
        return {"ok": True, "hotels": res}
    if a == "compare_prices":
        return {"ok": True, "quotes": hotel_service.compare(p.get("city", "Bhubaneswar"), p.get("max_price"))}
    if a == "read_hotel_info":
        info = hotel_service.info(p.get("hotel_id", ""))
        return {"ok": bool(info), "hotel": info, "error": None if info else "Hotel not found"}
    if a == "access_data":
        return {"ok": True, "data": {p.get("data_field"): "(synthetic) *****"}, "note": "synthetic demo data"}
    if a in ("request_booking", "request_payment"):
        r = hotel_service.accept_booking(p.get("hotel_id", ""), p.get("room_type"), it.amount)
        if not r["ok"]:
            t.add(target.name, requester.name, "EXECUTE", "Booking refused by hotel agent", r["error"], "fail")
            return r
        perm.spent_total += it.amount
        db.add(Booking(interaction_id=it.id, agent_id=requester.id, hotel_id=r["hotel_id"], hotel_name=r["hotel_name"], room_type=r["room_type"], amount=r["amount"], reference=r["reference"]))
        t.add(target.name, requester.name, "EXECUTE", f"SIMULATED booking confirmed: {r['hotel_name']} — {r['reference']}", f"₹{r['amount']:,} (no real payment is made)", "ok")
        audit.record(db, "BOOKING_EXECUTED", subject_key=requester.agent_key, actor=target.did, payload={"interaction": it.id, "reference": r["reference"], "amount": r["amount"], "simulated": True})
        return r
    return {"ok": False, "error": "unsupported action"}


# ---------------- human approval ----------------
def decide_approval(db: Session, approval_id: str, user, approve: bool, note: str | None) -> ApprovalRequest:
    ap = db.get(ApprovalRequest, approval_id)
    if not ap:
        raise HTTPException(404, "Approval request not found")
    if ap.owner_wallet != user.wallet_address:
        audit.record(db, "UNAUTHORIZED_OPERATION", severity="warning", subject_key=requester_key(db, ap), actor=user.wallet_address, payload={"operation": "approval_decision", "approval": ap.id})
        raise HTTPException(403, {"code": "UNAUTHORIZED_OPERATION", "message": "Only the owner can decide this approval"})
    if ap.status != "pending":
        raise HTTPException(409, f"Approval already {ap.status}")
    it = db.get(Interaction, ap.interaction_id)
    requester, target = db.get(Agent, it.requester_agent_id), db.get(Agent, it.target_agent_id)
    t = Trace(); t.steps = list(it.steps)
    now = _now()
    ap.decided_at, ap.decided_by, ap.decision_note = now, user.wallet_address, (note or None)
    if _aware(ap.expires_at) <= now:
        ap.status = "expired"; it.status, it.decision_code = "EXPIRED", "EXPIRED"
        t.add("TrustMesh", "Owner", "APPROVAL_EXPIRED", "Approval window expired", "", "fail"); it.steps = list(t.steps); db.commit()
        raise HTTPException(410, "Approval request expired")
    if not approve:
        ap.status = "rejected"; it.status, it.decision_code, it.decision_reason = "HUMAN_REJECTED", "HUMAN_REJECTED", note or "Owner rejected the request"
        t.add("Owner", "TrustMesh", "HUMAN_DECISION", "Owner REJECTED the request — no booking executed", note or "", "fail")
        _adjust_reputation(requester, -2)
        audit.record(db, "APPROVAL_REJECTED", severity="warning", subject_key=requester.agent_key, actor=user.wallet_address, payload={"interaction": it.id, "approval": ap.id, "note": note})
        it.steps = list(t.steps); db.commit()
        return ap
    t.add("Owner", "TrustMesh", "HUMAN_DECISION", "Owner APPROVED the request", note or "", "ok")
    # Re-verify EVERYTHING at execution time — stale authorization must never be reused.
    stale = None
    for aid, agent in ((target.id, target), (requester.id, requester)):
        cred = active_credential(db, agent)
        res = vc.verify_credential(db, cred.payload) if cred else {"status": "INVALID_SUBJECT", "valid": False}
        if not res["valid"]:
            stale = f"{agent.name} credential is now {res['status']}"; break
    pol = policy.evaluate(db, requester, it.action, it.amount, {"city": (it.params or {}).get("city")} if (it.params or {}).get("city") else {}, now)
    if not stale and not pol.allowed:
        stale = f"Permission no longer valid: {pol.code}"
    t.add("TrustMesh", requester.name, "RECHECK", "Re-verifying credentials and permission at execution time", stale or "Still valid", "fail" if stale else "ok")
    if stale:
        ap.status = "rejected"; ap.decision_note = f"auto-blocked: {stale}"
        it.status, it.decision_code, it.decision_reason = "REJECTED", "STALE_AUTHORIZATION", stale
        t.add("TrustMesh", requester.name, "DECISION", label("STALE_AUTHORIZATION"), stale, "fail")
        audit.record(db, "STALE_AUTHORIZATION_BLOCKED", severity="warning", subject_key=requester.agent_key, actor="policy-engine", payload={"interaction": it.id, "reason": stale})
        it.steps = list(t.steps); db.commit()
        return ap
    ap.status = "approved"
    audit.record(db, "APPROVAL_GRANTED", subject_key=requester.agent_key, actor=user.wallet_address, payload={"interaction": it.id, "approval": ap.id, "amount": it.amount})
    result = _execute(db, it, requester, target, pol.permission, t)
    it.status = "EXECUTED" if result.get("ok") else "REJECTED"
    it.decision_code = "AUTHORIZED" if result.get("ok") else "EXECUTION_FAILED"
    it.decision_reason = "Approved by owner and executed (simulated)" if result.get("ok") else result.get("error", "execution failed")
    it.result = result
    t.add("TrustMesh", requester.name, "DECISION", "AUTHORIZED — simulated booking executed" if result.get("ok") else "Execution failed", it.decision_reason, "ok" if result.get("ok") else "fail")
    _adjust_reputation(requester, +3 if result.get("ok") else 0)
    it.steps = list(t.steps); db.commit()
    return ap
