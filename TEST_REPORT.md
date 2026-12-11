# Test report

Everything below was executed in the build environment (Ubuntu 24, Node 22, Python 3.12, 1 CPU). Raw output is in `docs/results/`. Nothing is claimed that was not run.

## Summary
| Suite | Command | Result |
|---|---|---|
| Smart contracts | `cd contracts && npx hardhat test` | **20 passing** |
| Backend | `cd backend && python -m pytest app/tests` | **38 passed** (real local chain, isolated database) |
| Frontend components | `cd frontend && npm test` | **14 passed** |
| Frontend types | `npm run typecheck` | clean |
| Frontend lint | `npm run lint` | no warnings or errors |
| Frontend production build | `npm run build` | success, 15 routes |
| Live end-to-end | `./scripts/smoke.sh` | **28 of 28** checks, 15 of 15 pages return HTTP 200 |

## What each suite proves
**Contracts (20).** Registration and duplicates, input validation, owner-only update/deactivate, unknown agent, permission grant and check within limit, spend-limit breach, action not granted, multi-bit action rejected, expiry after time travel, immediate revocation and double-revoke, non-owner grant/update/revoke reverts, update after revoke reverts, inactive agent blocks permissions, invalid grant inputs, audit role gating, duplicate hash revert, role administration.

**Backend (38).** Wallet login and rejection of wrong signer, single-use nonces, invalid address and missing token; credential issuance and verification; tampering (capabilities, expiry, owner) fails; `EXPIRED`, `UNKNOWN_ISSUER`, `REVOKED`, `INVALID_SUBJECT`; non-owner cannot issue, revoke or deactivate; permissions anchored on-chain, least-privilege and validation errors; approval flow, explicit confirmation, no booking without approval; budget violation; cumulative budget; revocation blocks the next request **and** blocks an already-pending approval; on-chain revocation made directly by the owner is honored; dry-run policy check; human rejection; other wallets cannot see or decide approvals; deactivation cascades; the natural-language hotel workflow; API-key endpoint; all eight scenarios (and repeatability); audit chain integrity, on-chain proof, **tamper detection**; exports, dashboard, risk summary, QR; honest `pending` status when the chain is unreachable; owner-signed on-chain registration confirmed from chain state, and a mismatched transaction refused.

**Frontend (14).** Formatters; trace rendering, expansion of checks, empty state; sign-in handlers and error display; permission form validation (missing agent, zero spend on booking, non-numeric limit) sends nothing to the API; agent form validation and empty state; credential page rejects non-JSON, shows server verdict and checks, tamper button edits without re-signing.

**Live end-to-end (28).** Uses `ethers.js` (the library the browser uses) to sign in, so it proves browser-style signatures verify on the Python backend. Then: agent bootstrap and on-chain anchoring, owner matches on-chain, permission anchored, plain-language task parsed (₹5,000, Bhubaneswar), search, compare and booking request chained, booking held for approval, other wallet cannot read it, decision requires confirmation, approved booking is simulated, booking event anchored and **verified against the contract**, audit chain intact, and the 8 scenarios.

## The 8 required scenarios (live result)
| # | Expected | Actual | |
|---|---|---|---|
| 1 | AUTHORIZED, human approval, simulated booking | AUTHORIZED | pass |
| 2 | REJECTED BY POLICY ENGINE | REJECTED BY POLICY ENGINE | pass |
| 3 | INVALID SIGNATURE. ACCESS BLOCKED. | INVALID SIGNATURE. ACCESS BLOCKED. | pass |
| 4 | REVOKED. ACCESS BLOCKED. | REVOKED. ACCESS BLOCKED. | pass |
| 5 | EXPIRED. ACCESS BLOCKED. | EXPIRED. ACCESS BLOCKED. | pass |
| 6 | UNAUTHORIZED OPERATION | UNAUTHORIZED OPERATION (API) plus `NotPermissionOwner` contract revert | pass |
| 7 | NO BOOKING EXECUTED | NO BOOKING EXECUTED | pass |
| 8 | HIGH-RISK ALERT AND SECURITY LOG | HIGH-RISK ALERT AND SECURITY LOG | pass |

## Bugs found by testing, and fixed
1. **Silent no-chain test run.** The first backend run passed 11 tests while the chain was not actually connected (deployment file name mismatch). Fixed, and guard tests now fail if the chain is not live.
2. **Audit subject was a UUID where the contract needs `bytes32`**, which crashed the approval-decision path. Fixed at the root (subjects are normalised) and anchoring failures can no longer break a request.
3. **Security-lab scenario 4 was not isolated:** leftover live permissions from earlier scenarios correctly kept the agent allowed. The lab now starts each scenario from a clean slate for the agent (documented in the UI).
4. **`.env.example` inline comments were read as values** (would have set the relayer key and JWT secret to comment text). Comments moved to their own lines and re-verified.
5. Smaller: Hardhat could not download a compiler (blocked network) so it uses the bundled `solc` npm package; `CopyText` typing; an invalid Next.js page export; the approve toast could claim a booking when a stale-authorization block had occurred.

## Not tested (and why)
- **A real browser session.** No browser could be installed in the build environment, so there are **no screenshots** and no visual QA. Component tests and HTTP checks cover logic and routing, not pixels, layout or animation. Please click through the UI once before presenting.
- **MetaMask.** Not available in the environment; sign-in uses the same `ethers` signing path, which is tested with demo wallets. UI-submitted owner transactions are not implemented.
- **Polygon Amoy / any public testnet.** Configuration exists in `hardhat.config.js`; it was never deployed to.
- **PowerShell scripts.** Written but not executed (no PowerShell here). The commands they wrap were tested on Linux.
- **LLM integration.** No API key, so only the rule-based fallback ran.
- **PostgreSQL**, **Windows**, **macOS**, load and concurrency testing, and an independent security review.
