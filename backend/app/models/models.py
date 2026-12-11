"""SQLAlchemy models. Portable types only (JSON, String, DateTime) so the schema runs on SQLite and PostgreSQL."""
import uuid
from datetime import datetime, timezone
from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, Float
from sqlalchemy.orm import Mapped, mapped_column, relationship
from ..core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return str(uuid.uuid4())


class UTCDateTime(DateTime):
    """DateTime that always round-trips as timezone-aware UTC (SQLite drops tzinfo)."""
    cache_ok = True


def _dt():
    return mapped_column(DateTime(timezone=True), default=utcnow)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    wallet_address: Mapped[str] = mapped_column(String(42), unique=True, index=True)  # lowercase 0x...
    did: Mapped[str] = mapped_column(String(128), unique=True)
    display_name: Mapped[str] = mapped_column(String(80), default="")
    role: Mapped[str] = mapped_column(String(20), default="user")  # user | hotel_operator | admin
    created_at: Mapped[datetime] = _dt()


class AuthNonce(Base):
    __tablename__ = "auth_nonces"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    wallet_address: Mapped[str] = mapped_column(String(42), index=True)
    nonce: Mapped[str] = mapped_column(String(64))
    message: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used: Mapped[bool] = mapped_column(Boolean, default=False)


class TrustedIssuer(Base):
    __tablename__ = "trusted_issuers"
    did: Mapped[str] = mapped_column(String(128), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    public_key: Mapped[str] = mapped_column(String(128))  # base64 raw Ed25519
    created_at: Mapped[datetime] = _dt()


class Agent(Base):
    __tablename__ = "agents"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    agent_key: Mapped[str] = mapped_column(String(66), unique=True)  # bytes32 hex used on-chain
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(Text, default="")
    kind: Mapped[str] = mapped_column(String(32), default="custom")  # personal_booking | hotel_service | custom
    did: Mapped[str] = mapped_column(String(128), unique=True)
    owner_wallet: Mapped[str] = mapped_column(String(42), index=True)
    owner_did: Mapped[str] = mapped_column(String(128))
    public_key: Mapped[str] = mapped_column(String(128))              # base64 raw Ed25519
    encrypted_private_key: Mapped[str] = mapped_column(Text)          # Fernet token (simulated-agent custody; demo only)
    capabilities: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(12), default="active")  # active | inactive
    identity_hash: Mapped[str] = mapped_column(String(66), default="")
    chain_tx_hash: Mapped[str | None] = mapped_column(String(66), nullable=True)
    chain_status: Mapped[str] = mapped_column(String(16), default="none")
    reputation_score: Mapped[int] = mapped_column(Integer, default=50)
    registered_at: Mapped[datetime] = _dt()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Credential(Base):
    __tablename__ = "credentials"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    credential_id: Mapped[str] = mapped_column(String(80), unique=True)  # urn:uuid:...
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), index=True)
    issuer_did: Mapped[str] = mapped_column(String(128))
    subject_did: Mapped[str] = mapped_column(String(128))
    payload: Mapped[dict] = mapped_column(JSON)  # the signed credential exactly as issued
    status: Mapped[str] = mapped_column(String(12), default="active")  # active | revoked
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revocation_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    agent: Mapped[Agent] = relationship()


class Permission(Base):
    __tablename__ = "permissions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    permission_key: Mapped[str] = mapped_column(String(66), unique=True)  # bytes32 hex used on-chain
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), index=True)
    owner_wallet: Mapped[str] = mapped_column(String(42), index=True)
    allowed_actions: Mapped[list] = mapped_column(JSON)
    purpose: Mapped[str] = mapped_column(String(300), default="")
    resource_restrictions: Mapped[dict] = mapped_column(JSON, default=dict)  # e.g. {"cities": ["Bhubaneswar"]}
    max_spend: Mapped[int] = mapped_column(Integer, default=0)               # whole INR; cumulative budget
    spent_total: Mapped[int] = mapped_column(Integer, default=0)
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(12), default="active")        # active | revoked
    created_at: Mapped[datetime] = _dt()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    chain_tx_hash: Mapped[str | None] = mapped_column(String(66), nullable=True)
    chain_status: Mapped[str] = mapped_column(String(16), default="none")
    agent: Mapped[Agent] = relationship()


class Interaction(Base):
    __tablename__ = "interactions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    requester_agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), index=True)
    target_agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), index=True)
    owner_wallet: Mapped[str] = mapped_column(String(42), index=True)
    action: Mapped[str] = mapped_column(String(40))
    amount: Mapped[int] = mapped_column(Integer, default=0)
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    # AUTHORIZED | REJECTED | PENDING_APPROVAL | EXECUTED | HUMAN_REJECTED | EXPIRED
    status: Mapped[str] = mapped_column(String(24), default="PENDING")
    decision_code: Mapped[str] = mapped_column(String(40), default="")
    decision_reason: Mapped[str] = mapped_column(Text, default="")
    steps: Mapped[list] = mapped_column(JSON, default=list)       # the A2A sequence shown in the UI
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = _dt()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class RiskAssessment(Base):
    __tablename__ = "risk_assessments"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    interaction_id: Mapped[str | None] = mapped_column(ForeignKey("interactions.id"), nullable=True, index=True)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), index=True)
    score: Mapped[int] = mapped_column(Integer)
    category: Mapped[str] = mapped_column(String(12))  # LOW | MEDIUM | HIGH | CRITICAL
    anomalies: Mapped[list] = mapped_column(JSON, default=list)
    explanation: Mapped[str] = mapped_column(Text, default="")
    explanation_source: Mapped[str] = mapped_column(String(20), default="rules")  # rules | llm
    recommended_action: Mapped[str] = mapped_column(String(24))
    created_at: Mapped[datetime] = _dt()


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    interaction_id: Mapped[str] = mapped_column(ForeignKey("interactions.id"), unique=True)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), index=True)
    permission_id: Mapped[str] = mapped_column(ForeignKey("permissions.id"))
    owner_wallet: Mapped[str] = mapped_column(String(42), index=True)
    operation: Mapped[str] = mapped_column(String(40))
    amount: Mapped[int] = mapped_column(Integer, default=0)
    spending_limit: Mapped[int] = mapped_column(Integer, default=0)
    risk_score: Mapped[int] = mapped_column(Integer, default=0)
    summary: Mapped[dict] = mapped_column(JSON, default=dict)   # credential/permission status snapshot, reason, details
    status: Mapped[str] = mapped_column(String(12), default="pending")  # pending | approved | rejected | expired
    created_at: Mapped[datetime] = _dt()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decided_by: Mapped[str | None] = mapped_column(String(42), nullable=True)
    decision_note: Mapped[str | None] = mapped_column(String(300), nullable=True)


class Booking(Base):
    """SIMULATED booking. No real payment is ever made."""
    __tablename__ = "bookings"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    interaction_id: Mapped[str] = mapped_column(ForeignKey("interactions.id"), unique=True)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"))
    hotel_id: Mapped[str] = mapped_column(String(40))
    hotel_name: Mapped[str] = mapped_column(String(120))
    room_type: Mapped[str] = mapped_column(String(60))
    amount: Mapped[int] = mapped_column(Integer)
    reference: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16), default="SIMULATED")
    created_at: Mapped[datetime] = _dt()


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    seq: Mapped[int] = mapped_column(Integer, unique=True, index=True)
    event_type: Mapped[str] = mapped_column(String(48), index=True)
    severity: Mapped[str] = mapped_column(String(10), default="info")  # info | warning | critical
    subject_id: Mapped[str] = mapped_column(String(66), default="")     # bytes32 hex (agent / permission / interaction key)
    actor: Mapped[str] = mapped_column(String(64), default="")
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    prev_hash: Mapped[str] = mapped_column(String(66))
    event_hash: Mapped[str] = mapped_column(String(66), unique=True)
    created_at: Mapped[datetime] = _dt()
    chain_status: Mapped[str] = mapped_column(String(16), default="pending")  # pending | recorded | failed | disabled
    tx_hash: Mapped[str | None] = mapped_column(String(66), nullable=True)
    block_number: Mapped[int | None] = mapped_column(Integer, nullable=True)


class BlockchainTx(Base):
    __tablename__ = "blockchain_txs"
    tx_hash: Mapped[str] = mapped_column(String(66), primary_key=True)
    kind: Mapped[str] = mapped_column(String(32))
    contract: Mapped[str] = mapped_column(String(42))
    contract_name: Mapped[str] = mapped_column(String(40))
    method: Mapped[str] = mapped_column(String(40))
    from_address: Mapped[str] = mapped_column(String(42))
    block_number: Mapped[int] = mapped_column(Integer)
    gas_used: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(12))  # success | reverted
    network: Mapped[str] = mapped_column(String(40))
    chain_id: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = _dt()


class ApiKey(Base):
    __tablename__ = "api_keys"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), index=True)
    owner_wallet: Mapped[str] = mapped_column(String(42), index=True)
    label: Mapped[str] = mapped_column(String(80), default="")
    key_prefix: Mapped[str] = mapped_column(String(12))
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)  # sha256 of the key; plaintext shown once
    created_at: Mapped[datetime] = _dt()
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
