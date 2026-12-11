# Progress

| Stage | Status | Notes |
|---|---|---|
| 1. Architecture and setup | done | Monorepo. Hardhat compiles offline with the bundled solc-js because the compiler download host is blocked in the build sandbox. |
| 2. Smart contracts and tests | done | AgentRegistry, PermissionManager, AuditRegistry. 20 Hardhat tests. |
| 3. Backend and database | done | FastAPI + SQLAlchemy, 14 tables, Swagger at /docs. |
| 4. Identity and credentials | done | Ed25519 credentials, 6 verification results plus proof of possession, wallet nonce auth. |
| 5. Permission engine and revocation | done | Deterministic policy, cumulative budgets, revocation cascade, on-chain second check. |
| 6. AI agents and risk | done | Two agent runtimes, weighted risk rules, optional LLM wording. |
| 7. Frontend and wallet | done | 15 pages, MetaMask and demo-wallet sign-in. |
| 8. Integration | done | `scripts/smoke.sh`: 28 of 28 live checks. |
| 9. Testing and security checks | done | 20 + 38 + 14 tests, typecheck, lint, build. See TEST_REPORT.md. |
| 10. Docs and ZIP | done | README, START_HERE, DEMO_GUIDE, TEST_REPORT, docs/. |

## Not done / next steps
1. Click through the UI in a real browser and take screenshots into `screenshots/` (none exist yet).
2. Submit owner-signed registry transactions from the UI with MetaMask (backend confirmation endpoint exists and is tested).
3. Deploy to Polygon Amoy and set `EXPLORER_TX_URL`.
4. Run the PowerShell scripts on a Windows machine and fix anything that differs.
5. Optional: set `LLM_PROVIDER=anthropic` and an API key to try LLM-worded explanations.
6. Longer term: W3C-conformant DID/VC, key custody outside the backend, migrations, rate limiting.
