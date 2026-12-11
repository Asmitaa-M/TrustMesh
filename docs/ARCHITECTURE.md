# TrustMesh architecture

## System overview
```mermaid
flowchart LR
  U[Owner wallet<br/>MetaMask or demo wallet] -->|sign nonce| FE[Next.js UI]
  FE -->|REST + bearer token| API[FastAPI backend]
  subgraph Backend
    API --> ID[Identity<br/>DID + credentials]
    API --> POL[Policy engine<br/>deterministic]
    API --> RISK[Risk engine<br/>deterministic rules]
    API --> A2A[A2A orchestrator]
    API --> APPR[Approvals]
    A2A --> PBA[PersonalBookingAgent runtime]
    A2A --> HSA[HotelServiceAgent runtime<br/>synthetic data]
    API --> AUD[Audit service<br/>hash chain]
    DB[(SQLite / PostgreSQL)]
  end
  AUD -->|recordEvent hash| AR[AuditRegistry]
  API -->|register / grant / revoke| REG[AgentRegistry]
  API --> PM[PermissionManager]
  PM --> REG
  subgraph EVM chain
    REG
    PM
    AR
  end
  RISK -. optional wording only .-> LLM[(LLM)]
```

## Request pipeline (agent A asks agent B)
```mermaid
sequenceDiagram
  participant A as PersonalBookingAgent
  participant T as TrustMesh
  participant B as HotelServiceAgent
  participant O as Owner
  participant C as Chain
  A->>T: discover(capability)
  T-->>A: HotelServiceAgent
  A->>B: who are you?
  B->>T: credential
  T->>T: signature, issuer, expiry, revocation, subject, owner
  T->>B: fresh challenge
  B-->>T: signature (proof of possession)
  T->>T: same checks for A's credential
  T->>T: policy engine (action, scope, limit, expiry, revocation, on-chain check)
  T->>T: risk score 0-100
  alt blocked
    T-->>A: REJECTED (reason code)
  else sensitive
    T->>O: approval request
    O-->>T: approve / reject
    T->>T: re-verify credentials + permission
    T->>B: execute (simulated)
  end
  T->>C: anchor hash of audit event
```
Every box in the trace is rendered in the UI from the `steps` array stored with the interaction.

## Smart contracts
```mermaid
classDiagram
  class AgentRegistry {
    registerAgent(agentId, did, identityHash)
    updateAgentIdentity(agentId, did, identityHash)
    deactivateAgent(agentId)
    getAgentDetails(agentId)
    ownerOf(agentId) isActive(agentId)
  }
  class PermissionManager {
    grantPermission(id, agentId, actionMask, maxSpend, expiresAt, requiresApproval, purposeHash)
    updatePermission(id, actionMask, maxSpend, expiresAt, requiresApproval)
    revokePermission(id)
    checkPermission(id, action, amount) bool, reason
    getPermissionDetails(id)
  }
  class AuditRegistry {
    RECORDER_ROLE
    recordEvent(eventHash, subjectId, eventType)
    verifyEventHash(eventHash)
  }
  PermissionManager --> AgentRegistry : reads owner + active
```
- **Owner-only:** `msg.sender` must equal the agent's registered owner for grant/update/revoke. Custom errors (`NotAgentOwner`, `NotPermissionOwner`).
- **Actions** are a bitmask (search, read, compare, book, pay, data). `checkPermission` takes one bit.
- **AuditRegistry** uses OpenZeppelin `AccessControl`; only `RECORDER_ROLE` (the backend relayer) can write, duplicates revert, and only a hash + short type label + `bytes32` subject are stored.
- Solidity 0.8.24 checked arithmetic; no external calls other than a view into the registry; no payable functions; no loops over unbounded data.

Local deployment addresses are deterministic on a fresh Hardhat node (deployer account 0, nonces 0-2):
`AgentRegistry 0x5FbDB2315678afecb367f032d93F642f64180aa3`, `PermissionManager 0xe7f1725E7734CE288F8367e1Bb143E90bb3F0512`, `AuditRegistry 0x9fE46736679d2D9a65F0992F2272dE9f3c7fa6e0`. ABIs are in `contracts/deployments/abis/`.

## Identity model
| Thing | Identifier | Notes |
|---|---|---|
| Owner | `did:pkh:eip155:<chainId>:<address>` | a registered DID method for blockchain accounts |
| Agent | `did:trustmesh:agent:<uuid>` | DID-inspired; not a registered method, no resolver |
| Issuer | `did:trustmesh:issuer:<key fingerprint>` | Ed25519 key in `backend/data/issuer.json` (gitignored) |

Credential (simplified VC): `@context`, `id`, `type`, `issuer`, `issuanceDate`, `expirationDate`, `credentialSubject{id, agentName, agentKind, owner, ownerWallet, publicKey, capabilities}`, `proof{type, created, verificationMethod, proofValue}`. The signature covers the canonical JSON (sorted keys, no whitespace) of everything except `proof`.

## Audit chain
`event_hash = SHA-256(canonical{seq, type, severity, subject, actor, payload, prev_hash, timestamp})`. Verification recomputes every hash and link. A hash is recorded on-chain with `recordEvent`, and `verifyEventHash` proves it exists. Chain states: `recorded`, `pending` (node unreachable; retried by *Sync pending*), `failed`, `disabled` (events deliberately kept local, such as logins and public verifications).

## Database schema
```mermaid
erDiagram
  users ||--o{ agents : owns
  agents ||--o{ credentials : has
  agents ||--o{ permissions : receives
  agents ||--o{ interactions : requests
  interactions ||--o| risk_assessments : scored_by
  interactions ||--o| approval_requests : may_need
  interactions ||--o| bookings : may_create
  agents ||--o{ api_keys : integrates_via
  trusted_issuers ||--o{ credentials : issued
  audit_events }o--o| blockchain_txs : anchored_in
  users { string wallet_address PK  string did  string role }
  agents { string id PK  string agent_key  string did  string owner_wallet  string public_key  json capabilities  string status  string chain_status }
  credentials { string credential_id  json payload  string status  datetime expires_at }
  permissions { string permission_key  json allowed_actions  int max_spend  int spent_total  bool requires_approval  string status  datetime expires_at }
  interactions { string action  int amount  string status  string decision_code  json steps }
  risk_assessments { int score  string category  json anomalies  string recommended_action }
  approval_requests { string status  int amount  int spending_limit  datetime expires_at }
  audit_events { int seq  string event_type  string prev_hash  string event_hash  string chain_status  string tx_hash }
  blockchain_txs { string tx_hash PK  string contract_name  string method  int block_number  string status }
```
Plus `auth_nonces` (single-use sign-in challenges). Only portable column types are used, so the schema runs on PostgreSQL (not exercised in tests; there is no migration tool, tables are created at start-up).

## Risk rules (weights)
Credential problems: invalid signature 65, unknown issuer 60, revoked 55, invalid subject 50, expired 40. Policy denials: revoked permission 45, spend limit 35, not allowed or outside capabilities 30, resource scope 25, budget exhausted 25. Behaviour: repeated denials in 15 minutes (2: +10, 3-4: +25, 5+: +40), spend ratio >= 80% (+10), sensitive data access (+15). Categories: LOW < 25 <= MEDIUM < 50 <= HIGH < 75 <= CRITICAL. A score >= 75 blocks; >= 50 forces human approval.
