"""Deterministic policy engine. This is the ONLY component that can grant authorization.
Neither the risk engine nor any LLM can override a denial here."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from ..models import Agent, Permission
from ..blockchain.service import get_chain

ALL_ACTIONS = ["search_hotels", "read_hotel_info", "compare_prices", "request_booking", "request_payment", "access_data"]
SENSITIVE_ACTIONS = {"request_booking", "request_payment", "access_data"}
ACTION_LABELS = {"search_hotels": "Search hotels", "read_hotel_info": "Read hotel information", "compare_prices": "Compare prices",
                 "request_booking": "Request bookings", "request_payment": "Request payment", "access_data": "Access specific information"}
# which service capability a target agent must declare to serve each action
SERVICE_FOR_ACTION = {"search_hotels": "return_available_rooms", "read_hotel_info": "provide_hotel_info", "compare_prices": "provide_quotation",
                      "request_booking": "accept_booking", "request_payment": "accept_booking", "access_data": "provide_hotel_info"}

REASONS = {
    "OK": "All policy checks passed",
    "AGENT_INACTIVE": "Agent has been deactivated",
    "UNKNOWN_ACTION": "Action is not a recognised TrustMesh action",
    "OUTSIDE_CAPABILITIES": "Action is outside the agent's declared capabilities",
    "NO_PERMISSION": "No delegated permission exists for this agent",
    "ACTION_NOT_ALLOWED": "No permission covers this action",
    "REVOKED": "The permission was revoked by the owner",
    "EXPIRED": "The permission has expired",
    "RESOURCE_RESTRICTED": "Request falls outside the permitted resource scope",
    "SPEND_LIMIT_EXCEEDED": "Requested amount exceeds the maximum spending limit",
    "BUDGET_EXHAUSTED": "Cumulative spend would exceed the permission's budget",
}


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


@dataclass
class PolicyDecision:
    allowed: bool
    code: str
    reason: str
    permission: Permission | None = None
    requires_approval: bool = False
    limit: int = 0
    details: dict = field(default_factory=dict)

    def as_dict(self):
        p = self.permission
        return {"allowed": self.allowed, "code": self.code, "reason": self.reason, "requires_approval": self.requires_approval, "limit": self.limit,
                "permission_id": p.id if p else None, "details": self.details}


def evaluate(db: Session, agent: Agent, action: str, amount: int = 0, resource: dict | None = None, now: datetime | None = None) -> PolicyDecision:
    now = now or datetime.now(timezone.utc)
    resource = resource or {}

    def deny(code: str, perm: Permission | None = None, **details):
        return PolicyDecision(False, code, REASONS.get(code, code), perm, False, perm.max_spend if perm else 0, details)

    if action not in ALL_ACTIONS:
        return deny("UNKNOWN_ACTION")
    if agent.status != "active":
        return deny("AGENT_INACTIVE")
    if action not in (agent.capabilities or []):
        return deny("OUTSIDE_CAPABILITIES", declared=agent.capabilities)

    perms = db.query(Permission).filter(Permission.agent_id == agent.id).order_by(Permission.created_at.desc()).all()
    if not perms:
        return deny("NO_PERMISSION")
    covering = [p for p in perms if action in p.allowed_actions]
    if not covering:
        return deny("ACTION_NOT_ALLOWED")
    live = [p for p in covering if p.status == "active" and _aware(p.expires_at) > now]
    if not live:
        revoked = [p for p in covering if p.status == "revoked"]
        return deny("REVOKED", revoked[0]) if revoked else deny("EXPIRED", covering[0])

    first_failure: PolicyDecision | None = None
    for p in live:
        rr = p.resource_restrictions or {}
        cities = rr.get("cities")
        if cities and resource.get("city") and resource["city"].lower() not in [c.lower() for c in cities]:
            first_failure = first_failure or deny("RESOURCE_RESTRICTED", p, allowed_cities=cities, requested_city=resource["city"])
            continue
        fields_allowed = rr.get("data_fields")
        if action == "access_data" and (fields_allowed is None or resource.get("data_field") not in fields_allowed):
            first_failure = first_failure or deny("RESOURCE_RESTRICTED", p, allowed_data_fields=fields_allowed or [], requested_field=resource.get("data_field"))
            continue
        if amount > p.max_spend:
            first_failure = deny("SPEND_LIMIT_EXCEEDED", p, requested=amount, limit=p.max_spend)
            continue
        if p.spent_total + amount > p.max_spend:
            first_failure = first_failure or deny("BUDGET_EXHAUSTED", p, requested=amount, spent=p.spent_total, limit=p.max_spend)
            continue
        # off-chain policy passes — defence in depth: honour an on-chain revocation/expiry made directly by the owner
        chain_note = "not_anchored"
        if p.chain_status == "recorded":
            res = get_chain().check_permission(p.permission_key, action, amount)
            if res is None:
                chain_note = "chain_unavailable"
            elif not res[0]:
                return deny("ONCHAIN_" + res[1], p, onchain_reason=res[1])
            else:
                chain_note = "onchain_ok"
        needs = p.requires_approval and action in SENSITIVE_ACTIONS
        return PolicyDecision(True, "OK", REASONS["OK"], p, needs, p.max_spend,
                              {"requested": amount, "limit": p.max_spend, "spent": p.spent_total, "chain_check": chain_note})
    return first_failure or deny("ACTION_NOT_ALLOWED")
