from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator

Action = Literal["search_hotels", "read_hotel_info", "compare_prices", "request_booking", "request_payment", "access_data"]


class NonceIn(BaseModel):
    address: str


class VerifyIn(BaseModel):
    address: str
    signature: str = Field(min_length=100, max_length=200)
    display_name: str | None = Field(default=None, max_length=80)


class ProfileIn(BaseModel):
    display_name: str = Field(min_length=1, max_length=80)


class AgentIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    description: str = Field(default="", max_length=500)
    kind: Literal["personal_booking", "hotel_service", "custom"] = "custom"
    capabilities: list[str] | None = None

    @field_validator("name")
    @classmethod
    def strip(cls, v):
        return v.strip()


class AgentPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    capabilities: list[str] | None = None


class TxConfirmIn(BaseModel):
    tx_hash: str = Field(pattern=r"^0x[0-9a-fA-F]{64}$")


class CredentialIssueIn(BaseModel):
    ttl_hours: int = Field(default=24 * 30, ge=1, le=24 * 365)


class RevokeIn(BaseModel):
    reason: str = Field(default="revoked by owner", max_length=200)


class VerifyCredentialIn(BaseModel):
    credential: dict[str, Any]


class PermissionIn(BaseModel):
    agent_id: str
    allowed_actions: list[Action] = Field(min_length=1)
    purpose: str = Field(default="", max_length=300)
    resource_restrictions: dict[str, Any] = Field(default_factory=dict)
    max_spend: int = Field(ge=0, le=10_000_000, description="Maximum cumulative spend in whole INR")
    expires_in_hours: float | None = Field(default=24, gt=0, le=24 * 90)
    expires_at: datetime | None = None
    requires_approval: bool = True


class PermissionPatch(BaseModel):
    allowed_actions: list[Action] = Field(min_length=1)
    max_spend: int = Field(ge=0, le=10_000_000)
    expires_in_hours: float = Field(gt=0, le=24 * 90)
    requires_approval: bool = True


class PermissionCheckIn(BaseModel):
    agent_id: str
    action: Action
    amount: int = Field(default=0, ge=0, le=10_000_000)
    city: str | None = None


class InteractionIn(BaseModel):
    requester_agent_id: str
    target_agent_id: str | None = None
    action: Action
    amount: int = Field(default=0, ge=0, le=10_000_000)
    params: dict[str, Any] = Field(default_factory=dict)
    # security-lab only: present a caller-supplied credential instead of the agent's own
    requester_credential: dict[str, Any] | None = None
    target_credential: dict[str, Any] | None = None


class TaskIn(BaseModel):
    prompt: str = Field(min_length=5, max_length=500)
    agent_id: str
    auto_request_booking: bool = True


class DecisionIn(BaseModel):
    approve: bool
    note: str | None = Field(default=None, max_length=300)
    confirm: bool = Field(default=False, description="Client must send true to confirm the decision")


class ApiKeyIn(BaseModel):
    label: str = Field(default="", max_length=80)
