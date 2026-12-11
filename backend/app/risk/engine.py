"""Risk intelligence. Scores 0-100 with transparent weighted rules.
The LLM (optional) may only *write the explanation*; scores and recommendations are deterministic."""
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session
from ..models import Agent, Interaction, RiskAssessment
from ..permissions.engine import PolicyDecision, SENSITIVE_ACTIONS

CRED_WEIGHTS = {"INVALID_SIGNATURE": (65, "Credential signature invalid — possible forgery"), "EXPIRED": (40, "Presented identity credential is expired"),
                "REVOKED": (55, "Presented identity credential has been revoked"), "UNKNOWN_ISSUER": (60, "Credential issued by an untrusted issuer"),
                "INVALID_SUBJECT": (50, "Credential subject does not match the registered agent/owner"), "UNKNOWN_CREDENTIAL": (50, "Credential not found in issuer registry")}
POLICY_WEIGHTS = {"SPEND_LIMIT_EXCEEDED": (35, "Requested amount exceeds the spending limit"), "BUDGET_EXHAUSTED": (25, "Cumulative budget would be exceeded"),
                  "REVOKED": (45, "Agent used a revoked permission"), "EXPIRED": (25, "Agent used an expired permission"),
                  "ACTION_NOT_ALLOWED": (30, "Agent requested an action it was never granted"), "NO_PERMISSION": (30, "Agent has no delegated permission"),
                  "OUTSIDE_CAPABILITIES": (30, "Request is outside the agent's declared capabilities"), "RESOURCE_RESTRICTED": (25, "Request touches resources outside the permitted scope"),
                  "AGENT_INACTIVE": (45, "Deactivated agent attempted an action"), "UNKNOWN_ACTION": (20, "Unknown action requested")}


def category(score: int) -> str:
    return "LOW" if score < 25 else "MEDIUM" if score < 50 else "HIGH" if score < 75 else "CRITICAL"


def recommended(score: int, blocked: bool) -> str:
    if score >= 75: return "BLOCK_AND_ALERT"
    if blocked: return "BLOCK"
    if score >= 50: return "REQUIRE_APPROVAL"
    return "ALLOW"


def recent_denials(db: Session, agent_id: str, now: datetime, minutes: int = 15) -> int:
    since = now - timedelta(minutes=minutes)
    rows = db.query(Interaction).filter(Interaction.requester_agent_id == agent_id, Interaction.status == "REJECTED").all()
    return sum(1 for r in rows if (r.created_at if r.created_at.tzinfo else r.created_at.replace(tzinfo=timezone.utc)) >= since)


def assess(db: Session, *, agent: Agent, action: str, amount: int, policy: PolicyDecision, credential_statuses: list[str],
           now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    anomalies: list[dict] = []

    def add(rule: str, weight: int, desc: str):
        anomalies.append({"rule": rule, "weight": weight, "description": desc})

    for st in credential_statuses:
        if st in CRED_WEIGHTS:
            w, d = CRED_WEIGHTS[st]; add(f"CREDENTIAL_{st}", w, d)
    if not policy.allowed and policy.code in POLICY_WEIGHTS:
        w, d = POLICY_WEIGHTS[policy.code]; add(f"POLICY_{policy.code}", w, d)
    if not policy.allowed and policy.code.startswith("ONCHAIN_"):
        add(policy.code, 45, "On-chain permission contract denies this request")
    if policy.permission and policy.limit and amount:
        ratio = amount / policy.limit
        if policy.allowed and ratio >= 0.8:
            add("HIGH_SPEND_RATIO", 10, f"Amount is {ratio:.0%} of the spending limit")
        if not policy.allowed and policy.code == "SPEND_LIMIT_EXCEEDED":
            over = min(20, int((ratio - 1) * 40))
            if over > 0: add("SEVERE_OVERSPEND", over, f"Request is {ratio:.0%} of the limit")
    if action == "access_data":
        add("SENSITIVE_DATA_ACCESS", 15, "Request to access specific personal information")
    n = recent_denials(db, agent.id, now)
    if n >= 5: add("REPEATED_DENIALS", 40, f"{n} denied requests in the last 15 minutes (probing behaviour)")
    elif n >= 3: add("REPEATED_DENIALS", 25, f"{n} denied requests in the last 15 minutes")
    elif n == 2: add("REPEATED_DENIALS", 10, "2 denied requests in the last 15 minutes")

    score = min(100, sum(a["weight"] for a in anomalies))
    blocked = (not policy.allowed) or any(s != "VERIFIED" for s in credential_statuses)
    rec = recommended(score, blocked)
    return {"score": score, "category": category(score), "anomalies": anomalies, "recommended_action": rec,
            "explanation": template_explanation(score, anomalies, rec, action, amount), "explanation_source": "rules"}


def template_explanation(score: int, anomalies: list[dict], rec: str, action: str, amount: int) -> str:
    if not anomalies:
        return f"No anomalies detected for '{action}'. Risk is {category(score)} ({score}/100); no extra controls required."
    top = "; ".join(a["description"] for a in sorted(anomalies, key=lambda a: -a["weight"])[:3])
    verb = {"ALLOW": "proceed", "REQUIRE_APPROVAL": "require human approval", "BLOCK": "block the request", "BLOCK_AND_ALERT": "block the request and raise a security alert"}[rec]
    return f"Risk {category(score)} ({score}/100) for '{action}'{f' of ₹{amount:,}' if amount else ''}: {top}. Recommended action: {verb}."


def persist(db: Session, interaction_id: str | None, agent_id: str, r: dict) -> RiskAssessment:
    row = RiskAssessment(interaction_id=interaction_id, agent_id=agent_id, score=r["score"], category=r["category"], anomalies=r["anomalies"],
                         explanation=r["explanation"], explanation_source=r["explanation_source"], recommended_action=r["recommended_action"])
    db.add(row); db.flush()
    return row
