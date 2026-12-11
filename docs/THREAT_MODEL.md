# Threat model

Scope: the local prototype. Assets: owner funds and data, agent identity, permission integrity, audit integrity.

| # | Threat | Mitigation | Evidence |
|---|---|---|---|
| T1 | Agent claims a capability it was never granted | Signed capabilities in the credential; permissions limited to declared capabilities; policy engine check | backend tests `least_privilege`, scenario 2/8 |
| T2 | Forged or edited credential | Ed25519 signature over canonical contents verified against the trusted issuer key | scenario 3, `test_tampered_credential_fails` |
| T3 | Replayed or copied credential | Proof of possession: agent signs a fresh nonce bound to the verifier | trace step `PROOF_OF_POSSESSION` |
| T4 | Expired or revoked identity reused | Expiry and status registry checked on every request; deactivating an agent revokes its credentials and permissions | scenarios 4/5, `test_deactivate_agent_cascades` |
| T5 | Overspending by a delegated agent | Per-request and cumulative limits in the policy engine; on-chain per-request limit as second check | scenario 2, `test_cumulative_budget_enforced` |
| T6 | Another wallet changes someone's permission | Owner check in API; contract requires `msg.sender == owner` | scenario 6, Hardhat tests |
| T7 | Sensitive action without consent | Approval required; explicit `confirm=true`; owner-only decision | `test_no_booking_without_approval`, smoke test |
| T8 | Approval granted, then trust changes (stale authorization) | Credentials and permission re-verified at execution time | `test_revocation_blocks_immediately_and_blocks_stale_approval` |
| T9 | Wallet impersonation at sign-in | EIP-191 signature over a single-use, 5-minute nonce; nonce burned on any attempt | `test_wrong_signer_rejected`, `test_nonce_single_use` |
| T10 | Audit log edited after the fact | Hash chain plus on-chain anchoring; integrity check detects edits | `test_audit_tamper_detected` |
| T11 | Probing for weaknesses | Repeated denials raise the risk score, trigger alerts and eventually block | scenario 8 |
| T12 | LLM prompt injection or hallucination changes a decision | LLM never in the decision path; only wording of an explanation, labelled as such | by design; `explanation_source` field |
| T13 | Secrets leaking into the repository or ZIP | `.gitignore`; keys auto-generated into `backend/data/`; ZIP built from tracked files only | packaging step |
| T14 | Owner revokes on-chain but backend still allows | Policy engine calls `checkPermission` on-chain for anchored permissions | `test_onchain_revocation_by_owner_is_honoured_by_policy` |

## Not mitigated or out of scope (be honest in the pitch)
- **Compromised backend or issuer key.** The backend is a trusted component: it holds the issuer key and the simulated agents' keys. A real deployment needs HSM/KMS custody, key rotation and issuer governance.
- **Compromised owner wallet.** Anyone who controls the wallet controls the agents.
- **Demo wallets.** Public Hardhat keys are for local use only; `DEMO_MODE` must be false elsewhere.
- **Denial of service, rate limiting, brute-force throttling** beyond nonce burning are not implemented.
- **JWT sessions** are stored in `sessionStorage`; there is no refresh-token rotation or CSRF layer (bearer tokens in headers are not sent automatically by browsers).
- **Front-running, MEV and finality** on public chains are not considered (local chain only).
- **Privacy:** the audit explorer is visible to all signed-in users; payloads are synthetic and pseudonymous but would need access control in production.
- **No third-party security audit** of contracts or backend.
