# TrustMesh

**Verifiable identity and permissions for autonomous AI agents.** Built for Code Relay 5.0 (IIT Bhubaneswar), AI Web3 track, sub-track *Identity for AI Agents*.

TrustMesh does not trust an AI agent because it says it is trustworthy. For every request it independently verifies the agent's identity, owner, credential and permission, asks a human before anything sensitive happens, and writes the outcome to a tamper-evident log anchored on a blockchain.

> Hotels and bookings are **synthetic**. No real payment is ever made. This is a hackathon prototype, not a production-audited or fully W3C-compliant system (see [Known limitations](#known-limitations)).

## The demo in one sentence
A user says *"Find a hotel in Bhubaneswar and request a booking. My maximum budget is ₹5,000."* A `PersonalBookingAgent` finds the `HotelServiceAgent`, both prove who they are, the policy engine checks the ₹5,000 limit, a risk engine scores the request, the owner approves, a simulated booking is made, and the events are anchored on-chain.

## What is in the box
| Layer | What it does | Where |
|---|---|---|
| Smart contracts (Solidity 0.8.24, OpenZeppelin) | `AgentRegistry` (identity references), `PermissionManager` (owner-only grants, spend limits, expiry, revocation), `AuditRegistry` (role-gated audit hashes) | `contracts/` |
| Backend (FastAPI, SQLAlchemy, SQLite) | wallet-signature auth, credential issuance and verification, policy engine, risk engine, agent-to-agent orchestration, human approvals, hash-chained audit log, web3 integration | `backend/app/` |
| Frontend (Next.js, TypeScript, Tailwind) | 15 pages: dashboard, identity, registry, agent details, credentials, verification, permissions, interaction, risk, approvals, revocation, audit explorer, system status, security lab, landing | `frontend/` |
| Docs | architecture, threat model, pitch outline, demo script, test report | `docs/`, `*.md` |

## How a request is checked
Checks run in this order and stop at the first failure:
1. **Credential signature** (Ed25519 over canonical JSON). A single changed character fails it.
2. **Trusted issuer**, **expiry**, **revocation** against the issuer's status registry.
3. **Subject binding**: the credential's DID, public key and owner must match the registered agent, and the agent must be active.
4. **Proof of possession**: the agent signs a fresh challenge with its own key, so a copied credential is useless.
5. **Owner and capability checks.**
6. **Policy engine** (deterministic): action allowed, resource scope, per-request and cumulative spend limit, expiry, revocation, plus the on-chain `PermissionManager` as a second opinion.
7. **Risk engine** (deterministic weighted rules, score 0-100). A language model *may* word the explanation; it never decides anything.
8. **Human approval** for sensitive actions. Credentials and permission are re-verified at the moment of approval, so stale authorization cannot be reused.

## Quick start
See **[START_HERE.md](START_HERE.md)** (Windows PowerShell and Linux/macOS). Short version on Linux/macOS:
```bash
./scripts/setup.sh && ./scripts/smoke.sh
```
`smoke.sh` starts a local chain, deploys the contracts, starts the API and web UI, runs 28 end-to-end checks and shuts everything down.

## Verified results
Real outputs are in [`docs/results/`](docs/results) and summarised in [TEST_REPORT.md](TEST_REPORT.md):

| Suite | Result |
|---|---|
| Smart contracts (Hardhat) | 20 passing |
| Backend (pytest, real local chain) | 37 passing |
| Frontend components (vitest) | 14 passing |
| Frontend typecheck / lint / production build | clean / clean / success |
| Live end-to-end (ethers.js against running stack) | 28 of 28 checks |
| The 8 required security scenarios | all 8 behave as specified |

## The 8 security scenarios
Run them from the **Security lab** page or `POST /api/demo/scenarios/run-all`.

| # | Scenario | Result |
|---|---|---|
| 1 | ₹4,500 booking, ₹5,000 limit | AUTHORIZED after human approval; simulated booking succeeds |
| 2 | ₹7,000 booking, ₹5,000 limit | REJECTED BY POLICY ENGINE |
| 3 | Credential edited after signing | INVALID SIGNATURE. ACCESS BLOCKED. |
| 4 | Permission revoked, agent retries | REVOKED. ACCESS BLOCKED. |
| 5 | Expired credential | EXPIRED. ACCESS BLOCKED. |
| 6 | Different wallet modifies a permission | UNAUTHORIZED OPERATION (API) and `NotPermissionOwner` revert (contract) |
| 7 | Owner rejects a sensitive request | NO BOOKING EXECUTED |
| 8 | Repeated restricted requests | HIGH-RISK ALERT AND SECURITY LOG |

## Repository layout
```
contracts/   Solidity, Hardhat tests (test/), deploy script (scripts/), ABIs (deployments/abis/)
backend/     FastAPI app (app/api, core, models, schemas, services, agents, security, blockchain, identity, permissions, risk, tests)
frontend/    Next.js app (src/app, src/components, src/lib), vitest tests (tests/), e2e script (scripts/)
docs/        ARCHITECTURE.md, THREAT_MODEL.md, PITCH_DECK.md, results/
scripts/     setup/start/test scripts for PowerShell and bash
```
API documentation: run the backend and open http://127.0.0.1:8000/docs (Swagger).

## Key design decisions
- **Enforcement is off-chain and deterministic; the chain is the anchor and a second opinion.** If the owner revokes a permission directly on-chain, the backend honors it (tested). If the chain is down, enforcement continues and audit events are marked `pending`, never faked as recorded.
- **Only hashes go on-chain.** No names, personal data or credentials. Subjects are `bytes32` ids and events carry a hash plus a short type label.
- **Least privilege by construction.** A permission can only cover capabilities the agent declared (and signed into its credential).
- **Tamper-evident audit.** Each event hashes its contents and the previous event's hash; the hash is recorded in `AuditRegistry`. Editing the database breaks verification (tested).
- **LLM is optional and boxed in.** With no API key everything works with rule-based text, clearly labelled.

## Known limitations
These are deliberate and stated up front:
- **Not fully W3C-compliant.** DIDs and credentials follow the W3C *concepts* in a simplified form (Ed25519 over canonical JSON, no JSON-LD processing, no DID resolver). Users get real `did:pkh` identifiers; agents and the issuer use a DID-inspired `did:trustmesh` scheme.
- **Demo wallet signing.** For the public Hardhat test wallets the backend submits owner transactions on their behalf (`DEMO_CUSTODIAL_SIGNING`). With real MetaMask, agent and permission records stay `awaiting_owner_tx` because the UI does not yet submit owner-signed registry transactions itself; the backend can verify such a transaction (`POST /api/agents/{id}/chain-confirm`, tested at the API level, no UI for it yet).
- **Simulated agents hold their own keys in the backend**, encrypted at rest with a locally generated key. A real deployment would keep keys inside each agent's own runtime or an HSM.
- **Single trusted issuer** (TrustMesh). No federation or issuer governance.
- **Not tested here:** a real browser session and MetaMask (no browser available in the build environment), the Polygon Amoy testnet (config provided, not deployed), the PowerShell scripts, and the optional LLM path (no API key).
- **No independent security audit** of the contracts or backend.

## License
MIT for the hackathon submission. Hardhat dev keys used in demo mode are publicly known and have no value.
